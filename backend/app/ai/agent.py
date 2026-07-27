"""The agentic loop: the model reasons, calls tools, reads results, answers.

The dashboard answers WHAT is happening; the assistant answers WHY. The system
prompt pins the model to that role and to one hard rule — no number without a
tool result behind it. Every tool call is recorded in a trace that the UI shows
to the user, so an answer is always auditable ("which data did it look at?").

TOKEN DESIGN (why this file looks the way it does)
--------------------------------------------------
An agentic loop resends the ENTIRE conversation on every round, so cost grows
quadratically with rounds. Three rules keep it cheap:

1. STABLE PREFIX. Providers cache the longest common prefix of a request
   (OpenAI/Groq do it automatically above ~1k tokens). The system prompt is
   therefore a frozen constant — no dates, no row counts — and everything
   volatile is appended AFTER the history, so `system + tool schemas` stays
   byte-identical across requests and gets served from cache.
2. STRUCTURAL TRIMMING. Tool results are shrunk by dropping empty fields and
   capping rows BEFORE serialization — never by slicing the JSON string, which
   produces malformed JSON the model then has to guess around.
3. NO WORK TWICE. A repeated (tool, arguments) pair inside one conversation
   returns a pointer instead of the payload; the data is already in context.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Equipment, Intervention, InterventionStatus
from . import llm
from .tools import TOOLS, execute_tool

# A TOKEN BUDGET, not arbitrary caps. Most questions resolve in one tool round;
# the third round exists for follow-ups and is offered without tools so the
# model is forced to conclude.
MAX_ROUNDS = 3           # tool-call rounds before we force a final answer
MAX_RESULT_CHARS = 1500  # per tool result fed back to the model
MAX_ROWS_IN_RESULT = 12  # rows kept in any list inside a tool result
MAX_HISTORY = 6          # user/assistant messages kept from the conversation
MAX_USER_CHARS = 1200    # a question is kept nearly verbatim…
MAX_ASSISTANT_CHARS = 700  # …an earlier answer only needs to be recognisable
ANSWER_TOKENS = 1000     # output reservation for the final answer

# The system prompt is a FROZEN CONSTANT — see rule 1 above. Adding anything
# that varies per request (a date, a row count) silently disables prompt
# caching and roughly doubles the cost of every question.
SYSTEM_PROMPT = """You are the maintenance analysis assistant of ANTIV's intervention-tracking platform, used by the maintenance supervisor. The dashboard already shows WHAT is happening; your job is to explain WHY and recommend what to check or do next.

HARD RULES:
- Every number, machine name, date or case you state MUST come from a tool result in this conversation. Never estimate, extrapolate or invent figures. If the tools return no data, say exactly that.
- Plan before calling: request every tool you need for the question in ONE round (they run in parallel), then answer. Do not call a tool twice with the same arguments.
- Diagnosis ("why does X fail", "what causes Y"): find_similar_cases + cluster_failure_modes, and cite past cases with their date and the action that fixed them.
- Performance ("why was this week bad"): get_kpi_summary / compare_periods / get_pareto / get_failure_type_breakdown.
- What to service next: get_current_risks, and explain the driving factors.
- Machines are named, not numbered: call find_equipment first when you need an id.
- Tool argument conventions: dates are "YYYY-MM-DD" and default to the last 30 days; project_id / line_id / equipment_id are optional filters that default to the whole plant.
- Answer in the language of the question (English or French). Be concise and practical — a supervisor reads this on the floor. Short paragraphs or bullets, no headers unless the answer is long."""


# Corpus stats are shown to the model as context, not used for control flow, so
# a slightly stale value is harmless — but three aggregates per question is real
# latency on a large table. Refreshed at most once a minute.
_stats_cache: tuple[float, str] | None = None
_STATS_TTL_S = 60.0


def _corpus_context(db: Session) -> str:
    """Volatile facts, appended AFTER the cached prefix (never inside it)."""
    global _stats_cache
    now = time.monotonic()
    if _stats_cache is not None and now - _stats_cache[0] < _STATS_TTL_S:
        cached = _stats_cache[1]
    else:
        n_iv = db.scalar(
            select(func.count()).select_from(Intervention).where(Intervention.status == InterventionStatus.finished)
        ) or 0
        n_eq = db.scalar(select(func.count()).select_from(Equipment)) or 0
        bounds = db.execute(
            select(func.min(Intervention.date), func.max(Intervention.date)).where(
                Intervention.status == InterventionStatus.finished
            )
        ).one()
        span = f"{bounds[0]} to {bounds[1]}" if bounds[0] else "no data yet"
        cached = f"{n_iv} finished interventions across {n_eq} machines, covering {span}"
        _stats_cache = (now, cached)
    today = datetime.now(timezone.utc).date().isoformat()
    return f"Context: today is {today}. The database holds {cached}."


def _shrink(value, rows: int):
    """Drop empties and cap list lengths so a result serializes small AND stays
    valid JSON. Slicing the serialized string instead would truncate mid-token
    and hand the model malformed data."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if v is None or v == "" or v == [] or v == {}:
                continue
            out[k] = _shrink(v, rows)
        return out
    if isinstance(value, list):
        kept = [_shrink(v, rows) for v in value[:rows]]
        if len(value) > rows:
            kept.append(f"…{len(value) - rows} more rows omitted")
        return kept
    if isinstance(value, float):
        return round(value, 2)
    return value


def _serialize_result(result: dict) -> str:
    """Compact JSON within MAX_RESULT_CHARS, shrinking rows until it fits."""
    for rows in (MAX_ROWS_IN_RESULT, 6, 3, 1):
        text = json.dumps(_shrink(result, rows), default=str, separators=(",", ":"))
        if len(text) <= MAX_RESULT_CHARS:
            return text
    return text[:MAX_RESULT_CHARS]


def _call_key(name: str, args: dict) -> str:
    return name + "|" + json.dumps(args, sort_keys=True, default=str)


def run_agent(db: Session, conversation: list[dict]) -> dict:
    """conversation = [{role: 'user'|'assistant', content: str}, ...] ending
    with the new user message. Returns {reply, trace, model}."""
    # Order is deliberate: frozen system prompt first (cached with the tool
    # schemas), then history, then the volatile corpus note last.
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in conversation[-MAX_HISTORY:]:
        role = m.get("role")
        if role in ("user", "assistant") and m.get("content"):
            limit = MAX_USER_CHARS if role == "user" else MAX_ASSISTANT_CHARS
            messages.append({"role": role, "content": str(m["content"])[:limit]})
    messages.append({"role": "system", "content": _corpus_context(db)})

    trace: list[dict] = []
    seen: dict[str, str] = {}  # (tool, args) → the round it was answered in

    for round_no in range(MAX_ROUNDS):
        # Last round: no tools offered → the model must answer with what it has.
        offer_tools = TOOLS if round_no < MAX_ROUNDS - 1 else None
        msg = llm.chat(messages, tools=offer_tools, max_tokens=ANSWER_TOKENS)

        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return {"reply": msg.get("content") or "", "trace": trace, "model": llm.model_name()}

        # The API needs the assistant message echoed back before tool results.
        messages.append({
            "role": "assistant",
            "content": msg.get("content"),
            "tool_calls": tool_calls,
        })
        for call in tool_calls:
            name = call.get("function", {}).get("name", "")
            try:
                args = json.loads(call.get("function", {}).get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}

            key = _call_key(name, args)
            if key in seen:
                # Already answered earlier in this same conversation: the data is
                # still in context, so resending it would just pay twice.
                content = json.dumps({"note": f"Identical call already answered in round {seen[key]}; reuse it."})
                elapsed_ms = 0
                ok = True
            else:
                started = time.monotonic()
                result = execute_tool(db, name, args)
                elapsed_ms = int((time.monotonic() - started) * 1000)
                ok = "error" not in result
                content = _serialize_result(result)
                seen[key] = str(round_no + 1)

            trace.append({
                "tool": name,
                "arguments": args,
                "duration_ms": elapsed_ms,
                "ok": ok,
            })
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id", ""),
                "content": content,
            })

    # Defensive: MAX_ROUNDS exhausted and the model still asked for tools.
    return {
        "reply": "I could not finish the analysis within the allowed number of steps — try a more specific question.",
        "trace": trace,
        "model": llm.model_name(),
    }
