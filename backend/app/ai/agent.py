"""The agentic loop: the model reasons, calls tools, reads results, answers.

The dashboard answers WHAT is happening; the assistant answers WHY. The system
prompt pins the model to that role and to one hard rule — no number without a
tool result behind it. Every tool call is recorded in a trace that the UI shows
to the user, so an answer is always auditable ("which data did it look at?").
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

# These three numbers are a TOKEN BUDGET, not arbitrary caps. An agentic loop
# resends the whole conversation (system + tool schemas + every prior result)
# on each round, and API keys are capped per minute — so results are trimmed,
# history is short, and rounds are few. Raise them only with a bigger quota.
MAX_ROUNDS = 4           # tool-call rounds before we force a final answer
MAX_RESULT_CHARS = 2200  # per tool result fed back to the model
MAX_HISTORY = 6          # user/assistant turns kept from the conversation
ANSWER_TOKENS = 1200     # output reservation for the final answer


def _system_prompt(db: Session) -> str:
    n_iv = db.scalar(select(func.count()).select_from(Intervention).where(Intervention.status == InterventionStatus.finished)) or 0
    n_eq = db.scalar(select(func.count()).select_from(Equipment)) or 0
    bounds = db.execute(
        select(func.min(Intervention.date), func.max(Intervention.date)).where(
            Intervention.status == InterventionStatus.finished
        )
    ).one()
    span = f"{bounds[0]} to {bounds[1]}" if bounds[0] else "no data yet"
    today = datetime.now(timezone.utc).date().isoformat()
    return f"""You are the maintenance analysis assistant of ANTIV's intervention-tracking platform, used by the maintenance supervisor. The dashboard already shows WHAT is happening; your job is to explain WHY and recommend what to check or do next.

HARD RULES:
- Every number, machine name, date or case you state MUST come from a tool result in this conversation. Never estimate, extrapolate or invent figures. If the tools return no data for a question, say exactly that.
- For diagnosis questions ("why does X fail", "what causes Y"), use find_similar_cases and cluster_failure_modes — cite the past cases (their dates and what action fixed them) as evidence.
- For performance questions ("why was this week bad"), use get_kpi_summary / compare_periods / get_pareto / get_failure_type_breakdown.
- For "what should we service next", use get_current_risks and explain the factors.
- Machines are referenced by name in conversation: resolve them with find_equipment first when you need an id.
- Be concise and practical: a maintenance supervisor reads this on the floor. Use short paragraphs or bullet lists, no headers unless the answer is long. Reply in the language of the user's question (English or French).

Context: today is {today}. The database holds {n_iv} finished interventions across {n_eq} machines, covering {span}."""


def run_agent(db: Session, conversation: list[dict]) -> dict:
    """conversation = [{role: 'user'|'assistant', content: str}, ...] ending
    with the new user message. Returns {reply, trace, model}."""
    messages: list[dict] = [{"role": "system", "content": _system_prompt(db)}]
    for m in conversation[-MAX_HISTORY:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": str(m["content"])[:4000]})

    trace: list[dict] = []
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
            started = time.monotonic()
            result = execute_tool(db, name, args)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            trace.append({
                "tool": name,
                "arguments": args,
                "duration_ms": elapsed_ms,
                "ok": "error" not in result,
            })
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id", ""),
                "content": json.dumps(result, default=str)[:MAX_RESULT_CHARS],
            })

    # Defensive: MAX_ROUNDS exhausted and the model still asked for tools.
    return {
        "reply": "I could not finish the analysis within the allowed number of steps — try a more specific question.",
        "trace": trace,
        "model": llm.model_name(),
    }
