# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Weekly AI report — data first, prose second.

Two strictly separated stages:

1. build_report_data(): DETERMINISTIC. Calls the same tool/query code the
   dashboard uses and assembles every figure, table and chart payload the
   report will show. Charts are data structures the frontend renders with
   Recharts — numbers never pass through the LLM on their way to the screen.

2. LLM narrative: given stage-1's JSON, the model writes ONLY prose
   (executive summary, highlights, concerns, recommendations). If the model is
   down or unconfigured, the report still exists with status "no_ai".
"""
from __future__ import annotations

import json
import logging
from datetime import date as date_type, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AiReport
from ..routers import kpi as kpi_router
from . import llm
from .tools import get_current_risks, get_parts_by_equipment, list_interventions_tool

logger = logging.getLogger("uvicorn.error")


def last_completed_week(today: date_type | None = None) -> tuple[int, int]:
    """The ISO week that just finished (reports look back, never at a partial week)."""
    today = today or datetime.now(timezone.utc).date()
    last_sunday = today - timedelta(days=today.isoweekday())
    iso = last_sunday.isocalendar()
    return iso.year, iso.week


def _week_bounds(year: int, cw: int) -> tuple[date_type, date_type]:
    monday = date_type.fromisocalendar(year, cw, 1)
    return monday, monday + timedelta(days=6)


def _rollup(rows) -> dict:
    n = sum(r.interventions for r in rows)
    downtime = sum(r.downtime_hours or 0 for r in rows)
    planned = sum(r.operating_hours or 0 for r in rows)
    mttr_weighted = (
        sum((r.mttr_minutes or 0) * r.interventions for r in rows) / n if n else None
    )
    return {
        "interventions": n,
        "downtime_hours": round(downtime, 1),
        "planned_hours": round(planned, 1),
        "availability_pct": round(max(0.0, (1 - downtime / planned) * 100), 2) if planned else None,
        "mttr_minutes": round(mttr_weighted, 1) if mttr_weighted is not None else None,
    }


def build_report_data(db: Session, year: int, cw: int) -> dict:
    """Stage 1 — every number in the report, computed by platform code."""
    start, end = _week_bounds(year, cw)
    prev_start, prev_end = start - timedelta(days=7), end - timedelta(days=7)

    per_project = kpi_router.kpi_summary(None, db, group_by="project", date_from=start, date_to=end)
    prev_rows = kpi_router.kpi_summary(None, db, group_by="project", date_from=prev_start, date_to=prev_end)
    try:
        trend = kpi_router.weekly_trend(None, db, weeks=12)
    except Exception:  # kpi_weekly matview is Postgres-only (absent on SQLite tests)
        trend = []
    pareto = kpi_router.pareto(None, db, date_from=start, date_to=end, top=8)
    failures = kpi_router.failure_type_breakdown(None, db, date_from=start, date_to=end)
    parts_eq = get_parts_by_equipment(db, date_from=start.isoformat(), date_to=end.isoformat(), top=8)
    longest = list_interventions_tool(db, date_from=start.isoformat(), date_to=end.isoformat(), limit=20)
    notables = sorted(
        (iv for iv in longest["interventions"] if iv.get("downtime_minutes")),
        key=lambda iv: iv["downtime_minutes"], reverse=True,
    )[:3]
    risks = get_current_risks(db, top=5)

    overall = _rollup(per_project)
    prev = _rollup(prev_rows)
    return {
        "period": {
            "year": year, "cw": cw,
            "from": start.isoformat(), "to": end.isoformat(),
            "label": f"Week {cw} · {year} ({start.isoformat()} → {end.isoformat()})",
        },
        "overall": overall,
        "previous_week": prev,
        "delta": {
            "interventions": overall["interventions"] - prev["interventions"],
            "downtime_hours": round(overall["downtime_hours"] - prev["downtime_hours"], 1),
        },
        "per_project": [r.model_dump() for r in per_project],
        "charts": [
            {
                "id": "trend_availability", "kind": "line", "title": "Availability — last 12 weeks",
                "x_key": "week", "value_key": "availability_pct", "unit": "%",
                "data": [{"week": f"W{t.cw}·{t.year}", "availability_pct": t.availability_pct} for t in trend],
            },
            {
                "id": "trend_downtime", "kind": "line", "title": "Downtime — last 12 weeks",
                "x_key": "week", "value_key": "downtime_hours", "unit": "h",
                "data": [{"week": f"W{t.cw}·{t.year}", "downtime_hours": t.downtime_hours} for t in trend],
            },
            {
                "id": "pareto", "kind": "barh", "title": "Downtime by machine (this week)",
                "x_key": "equipment_name", "value_key": "downtime_hours", "unit": "h",
                "data": [r.model_dump() for r in pareto],
            },
            {
                "id": "failure_types", "kind": "barh", "title": "Interventions by failure type (this week)",
                "x_key": "failure_type", "value_key": "count", "unit": "",
                "data": [r.model_dump() for r in failures],
            },
            {
                "id": "parts_by_machine", "kind": "barh", "title": "Spare parts consumed by machine (this week)",
                "x_key": "equipment_name", "value_key": "total_quantity", "unit": "",
                "data": parts_eq["machines"],
            },
        ],
        "notable_interventions": notables,
        "current_risks": risks,
    }


NARRATIVE_PROMPT = """You are writing the narrative of a weekly maintenance report for plant management.
Below is the report's data, computed by the platform's own tools. Write ONLY prose around it.

HARD RULES:
- Use ONLY figures present in the data. Quote them exactly as given (same rounding). Never compute, estimate or invent a number.
- If a section of the data is empty, skip it silently.
- Tone: factual, direct, for a plant manager. No hype.

Return STRICT JSON, nothing else, with exactly these keys:
{"executive_summary": "3-5 sentences on the week",
 "highlights": ["2-4 short bullet points of what went well or improved"],
 "concerns": ["2-4 short bullet points of what needs attention, with the machine/figure"],
 "recommendations": ["2-4 concrete actions for next week"]}

DATA:
"""


def _digest(data: dict) -> dict:
    """The narrative only needs the headline facts, not every chart point.
    Sending the full data blob would blow the per-minute token budget — and the
    charts are rendered from `data` by the frontend anyway, so the model never
    needs to see them."""
    charts = {c["id"]: c for c in data["charts"]}

    def top(chart_id: str, label_key: str, value_key: str, n: int = 5) -> list[dict]:
        rows = charts.get(chart_id, {}).get("data", [])[:n]
        return [{"name": r.get(label_key), "value": r.get(value_key)} for r in rows]

    return {
        "period": data["period"]["label"],
        "this_week": data["overall"],
        "previous_week": data["previous_week"],
        "change_vs_previous_week": data["delta"],
        "per_project": [
            {k: p[k] for k in ("scope_name", "interventions", "downtime_hours", "availability_pct", "mttr_minutes")}
            for p in data["per_project"][:8]
        ],
        "worst_machines_by_downtime_hours": top("pareto", "equipment_name", "downtime_hours"),
        "failure_types_by_count": top("failure_types", "failure_type", "count"),
        "parts_consumed_by_machine": top("parts_by_machine", "equipment_name", "total_quantity", 3),
        "longest_interventions": [
            {k: iv.get(k) for k in ("machine", "date", "failure_type", "downtime_minutes", "problem")}
            for iv in data["notable_interventions"]
        ],
        "machines_at_risk": [
            {"machine": r.get("equipment_name"), "risk_score": r.get("score"), "level": r.get("risk_level")}
            for r in data["current_risks"].get("top_risks", [])[:5]
        ],
    }


def _narrative(data: dict) -> tuple[dict, str]:
    """Stage 2 — returns (narrative_json, status)."""
    if not llm.is_configured():
        return {}, "no_ai"
    try:
        msg = llm.chat(
            [{"role": "user", "content": NARRATIVE_PROMPT + json.dumps(_digest(data), default=str)}],
            temperature=0.3,
        )
        raw = (msg.get("content") or "").strip()
        # Tolerate a fenced code block around the JSON.
        if raw.startswith("```"):
            raw = raw.strip("`")
            raw = raw[raw.find("{"):raw.rfind("}") + 1]
        narrative = json.loads(raw)
        if not isinstance(narrative, dict):
            raise ValueError("narrative is not an object")
        return narrative, "complete"
    except (llm.LlmError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Weekly report narrative unavailable: %s", exc)
        return {}, "no_ai"


def generate_report(db: Session, year: int | None = None, cw: int | None = None, user_id: int | None = None) -> AiReport:
    """Build (or rebuild) the report for one ISO week. Defaults to the week
    that just ended. Regenerating replaces the existing week's report."""
    if year is None or cw is None:
        year, cw = last_completed_week()
    start, end = _week_bounds(year, cw)

    data = build_report_data(db, year, cw)
    narrative, status = _narrative(data)

    report = db.scalar(select(AiReport).where(AiReport.year == year, AiReport.cw == cw))
    if report is None:
        report = AiReport(year=year, cw=cw, period_start=start, period_end=end)
        db.add(report)
    report.period_start = start
    report.period_end = end
    report.status = status
    report.model = llm.model_name() if status == "complete" else ""
    report.data = json.dumps(data, default=str)
    report.narrative = json.dumps(narrative, default=str)
    report.generated_by = user_id
    db.commit()
    db.refresh(report)
    return report
