# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""The assistant's toolbox — every number the AI can cite comes from here.

Each tool is a plain Python function over the database, reusing the SAME query
code the dashboard endpoints use (the KPI router functions are called directly;
their AdminUser parameter is a FastAPI dependency that does not apply to
in-process calls — authorization happens at the /api/assistant endpoint).
Results are compact JSON-safe dicts: top-N rows, rounded figures, truncated
text, so a whole multi-tool conversation stays well inside the model context.

To add a tool: write the function, append a spec to TOOLS. Nothing else.
"""
from __future__ import annotations

from datetime import date as date_type, datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..models import Equipment, Intervention, InterventionStatus, Line, Project, User, UserRole
from ..routers import kpi as kpi_router
from ..routers.predictions import list_predictions
from . import clustering as clustering_mod
from . import retrieval

MAX_LIST_ROWS = 20
TEXT_TRUNCATE = 250


def _parse_date(value: str | None, fallback_days_ago: int | None = None) -> date_type | None:
    if value:
        return date_type.fromisoformat(value)
    if fallback_days_ago is not None:
        return datetime.now(timezone.utc).date() - timedelta(days=fallback_days_ago)
    return None


def _period(args: dict) -> tuple[date_type, date_type]:
    """Default period when the model omits dates: the last 30 days."""
    return (
        _parse_date(args.get("date_from"), fallback_days_ago=30),
        _parse_date(args.get("date_to"), fallback_days_ago=0),
    )


def _scope(args: dict) -> dict:
    return {
        "project_id": args.get("project_id"),
        "line_id": args.get("line_id"),
        "equipment_id": args.get("equipment_id"),
    }


def _iv_brief(iv: Intervention) -> dict:
    return {
        "intervention_id": iv.id,
        "date": iv.date.isoformat(),
        "machine": iv.equipment.name,
        "line": iv.equipment.line.name,
        "project": iv.equipment.line.project.name,
        "technician": iv.technician.full_name,
        "failure_type": iv.failure_type,
        "kind": getattr(iv.kind, "value", str(iv.kind)),
        "status": iv.status.value,
        "problem": (iv.problem_description or "")[:TEXT_TRUNCATE],
        "action_taken": (iv.action_taken or "")[:TEXT_TRUNCATE],
        "downtime_minutes": round(iv.downtime_seconds / 60, 1) if iv.downtime_seconds else None,
        "repair_minutes": round(iv.repair_time_seconds / 60, 1) if iv.repair_time_seconds else None,
        "parts_used": [f"{p.part_name} ×{float(p.quantity):g}" for p in iv.parts],
    }


# ---------------------------------------------------------------- KPI tools
def get_kpi_summary(db: Session, **args) -> dict:
    date_from, date_to = _period(args)
    rows = kpi_router.kpi_summary(
        None, db, group_by=args.get("group_by", "project"),
        date_from=date_from, date_to=date_to, **_scope(args),
    )
    return {
        "period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
        "rows": [r.model_dump() for r in rows[:30]],
    }


def get_weekly_trend(db: Session, **args) -> dict:
    rows = kpi_router.weekly_trend(
        None, db, weeks=int(args.get("weeks", 12)),
        project_id=args.get("project_id"), line_id=args.get("line_id"), equipment_id=args.get("equipment_id"),
    )
    return {"weeks": [r.model_dump() for r in rows]}


def compare_periods(db: Session, **args) -> dict:
    """KPI rollup of two periods side by side — the 'why is this week worse?' tool."""
    def rollup(date_from: date_type, date_to: date_type) -> dict:
        rows = kpi_router.kpi_summary(
            None, db, group_by="project", date_from=date_from, date_to=date_to,
            project_id=args.get("project_id"), line_id=args.get("line_id"), equipment_id=args.get("equipment_id"),
        )
        n = sum(r.interventions for r in rows)
        downtime = sum(r.downtime_hours or 0 for r in rows)
        return {
            "from": date_from.isoformat(), "to": date_to.isoformat(),
            "interventions": n,
            "downtime_hours": round(downtime, 1),
            "per_project": [
                {"project": r.scope_name, "interventions": r.interventions, "downtime_hours": r.downtime_hours,
                 "availability_pct": r.availability_pct, "mttr_minutes": r.mttr_minutes}
                for r in rows
            ],
        }

    a = rollup(date_type.fromisoformat(args["period_a_from"]), date_type.fromisoformat(args["period_a_to"]))
    b = rollup(date_type.fromisoformat(args["period_b_from"]), date_type.fromisoformat(args["period_b_to"]))
    return {
        "period_a": a, "period_b": b,
        "delta": {
            "interventions": b["interventions"] - a["interventions"],
            "downtime_hours": round(b["downtime_hours"] - a["downtime_hours"], 1),
        },
    }


def get_pareto(db: Session, **args) -> dict:
    date_from, date_to = _period(args)
    rows = kpi_router.pareto(
        None, db, date_from=date_from, date_to=date_to,
        project_id=args.get("project_id"), line_id=args.get("line_id"), top=int(args.get("top", 10)),
    )
    return {"period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
            "machines_by_downtime": [r.model_dump() for r in rows]}


def get_failure_type_breakdown(db: Session, **args) -> dict:
    date_from, date_to = _period(args)
    rows = kpi_router.failure_type_breakdown(
        None, db, date_from=date_from, date_to=date_to,
        project_id=args.get("project_id"), line_id=args.get("line_id"),
    )
    return {"period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
            "failure_types": [r.model_dump() for r in rows]}


def get_parts_usage(db: Session, **args) -> dict:
    date_from, date_to = _period(args)
    rows = kpi_router.parts_usage(
        None, db, date_from=date_from, date_to=date_to,
        project_id=args.get("project_id"), line_id=args.get("line_id"),
        equipment_id=args.get("equipment_id"), top=int(args.get("top", 15)),
    )
    return {"period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
            "parts": [r.model_dump() for r in rows]}


def get_parts_by_equipment(db: Session, **args) -> dict:
    date_from, date_to = _period(args)
    rows = kpi_router.parts_by_equipment(
        None, db, date_from=date_from, date_to=date_to,
        project_id=args.get("project_id"), line_id=args.get("line_id"), top=int(args.get("top", 15)),
    )
    return {"period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
            "machines": [r.model_dump() for r in rows]}


# ---------------------------------------------------------- catalogue tools
def get_plant_summary(db: Session, **args) -> dict:
    """Whole-plant counts AND a per-project breakdown with names, IDs, and
    intervention totals. The ONLY correct source for "how many machines /
    projects / lines do we have" and for "list all projects" — find_equipment
    truncates to 20 matches and must never be used to answer a count or
    enumeration question."""
    n_eq_total = db.scalar(select(func.count()).select_from(Equipment)) or 0
    n_eq_active = db.scalar(
        select(func.count()).select_from(Equipment).where(Equipment.is_active.is_(True))
    ) or 0
    n_lines = db.scalar(select(func.count()).select_from(Line)) or 0
    n_tech = db.scalar(
        select(func.count()).select_from(User).where(User.role == UserRole.technician, User.is_active.is_(True))
    ) or 0
    n_iv_finished = db.scalar(
        select(func.count()).select_from(Intervention).where(Intervention.status == InterventionStatus.finished)
    ) or 0
    n_iv_open = db.scalar(
        select(func.count()).select_from(Intervention).where(Intervention.status == InterventionStatus.in_progress)
    ) or 0
    bounds = db.execute(
        select(func.min(Intervention.date), func.max(Intervention.date)).where(
            Intervention.status == InterventionStatus.finished
        )
    ).one()

    projects = list(db.scalars(select(Project).order_by(Project.name)))
    iv_counts = dict(
        db.execute(
            select(Line.project_id, func.count(Intervention.id))
            .join(Equipment, Equipment.line_id == Line.id)
            .join(Intervention, Intervention.equipment_id == Equipment.id)
            .group_by(Line.project_id)
        ).all()
    )
    line_counts = dict(
        db.execute(
            select(Line.project_id, func.count(Line.id)).group_by(Line.project_id)
        ).all()
    )
    eq_counts = dict(
        db.execute(
            select(Line.project_id, func.count(Equipment.id))
            .join(Equipment, Equipment.line_id == Line.id)
            .group_by(Line.project_id)
        ).all()
    )

    return {
        "total_equipment": n_eq_total,
        "active_equipment": n_eq_active,
        "inactive_equipment": n_eq_total - n_eq_active,
        "projects": len(projects),
        "project_list": [
            {
                "project_id": p.id,
                "name": p.name,
                "lines": line_counts.get(p.id, 0),
                "equipment": eq_counts.get(p.id, 0),
                "total_interventions": iv_counts.get(p.id, 0),
            }
            for p in projects
        ],
        "lines": n_lines,
        "active_technicians": n_tech,
        "finished_interventions": n_iv_finished,
        "open_interventions_waiting_or_in_progress": n_iv_open,
        "history_span": {
            "from": bounds[0].isoformat() if bounds[0] else None,
            "to": bounds[1].isoformat() if bounds[1] else None,
        },
    }


def find_equipment(db: Session, **args) -> dict:
    """Fuzzy machine lookup so the model can map 'crimpmatic 7' to an id.

    NOT a count tool: matches are capped at MAX_LIST_ROWS. Called with no name
    it still only returns the first page — use get_plant_summary for "how many
    machines do we have" questions, never this list's length."""
    q = (args.get("name") or "").strip().lower()
    query = (
        select(Equipment)
        .options(joinedload(Equipment.line).joinedload(Line.project))
        .order_by(Equipment.name)
    )
    all_matches = [
        eq for eq in db.scalars(query)
        if not q or q in eq.name.lower() or (eq.serial_no and q in eq.serial_no.lower())
        or q in eq.line.name.lower() or q in eq.line.project.name.lower()
    ]
    rows = all_matches[:MAX_LIST_ROWS]
    return {
        "total_matches": len(all_matches),
        "matches": [
            {"equipment_id": eq.id, "machine": eq.name, "line": eq.line.name,
             "project": eq.line.project.name, "serial_no": eq.serial_no, "active": eq.is_active}
            for eq in rows
        ],
    }


def get_machine_profile(db: Session, **args) -> dict:
    eq = db.get(Equipment, int(args["equipment_id"]))
    if eq is None:
        return {"error": f"No equipment with id {args['equipment_id']}"}
    ivs = list(
        db.scalars(
            select(Intervention)
            # segments: repair_time_seconds is aggregated below.
            .options(selectinload(Intervention.parts), selectinload(Intervention.segments))
            .where(Intervention.equipment_id == eq.id, Intervention.status == InterventionStatus.finished)
            .order_by(Intervention.date.desc())
        )
    )
    by_type: dict[str, int] = {}
    parts_count: dict[str, float] = {}
    for iv in ivs:
        by_type[iv.failure_type] = by_type.get(iv.failure_type, 0) + 1
        for p in iv.parts:
            parts_count[p.part_name] = parts_count.get(p.part_name, 0) + float(p.quantity)
    repairs = [iv.repair_time_seconds for iv in ivs if iv.repair_time_seconds]
    return {
        "equipment_id": eq.id,
        "machine": eq.name,
        "line": eq.line.name,
        "project": eq.line.project.name,
        "serial_no": eq.serial_no,
        "manufacturer": eq.manufacturer,
        "model": eq.model,
        "notes": (eq.notes or "")[:TEXT_TRUNCATE],
        "shifts_per_day": eq.n_shift,
        "hours_per_shift": float(eq.h_shift),
        "active": eq.is_active,
        "total_interventions": len(ivs),
        "last_intervention_date": ivs[0].date.isoformat() if ivs else None,
        "avg_repair_minutes": round(sum(repairs) / len(repairs) / 60, 1) if repairs else None,
        "total_downtime_hours": round(sum(iv.downtime_seconds or 0 for iv in ivs) / 3600, 1),
        "failure_types": sorted(
            ({"type": t, "count": c} for t, c in by_type.items()), key=lambda x: x["count"], reverse=True
        )[:8],
        "top_parts_used": sorted(
            ({"part": p, "quantity": round(q, 1)} for p, q in parts_count.items()),
            key=lambda x: x["quantity"], reverse=True,
        )[:8],
    }


# ------------------------------------------------------- intervention tools
def list_interventions_tool(db: Session, **args) -> dict:
    date_from, date_to = _period(args)
    query = (
        select(Intervention)
        .options(
            joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
            joinedload(Intervention.technician),
            selectinload(Intervention.parts),
            # _row() reads repair_time_seconds → walks the lazy `segments`.
            selectinload(Intervention.segments),
        )
        .join(Intervention.equipment)
        .join(Equipment.line)
        .where(Intervention.date >= date_from, Intervention.date <= date_to)
        .order_by(Intervention.stop_time.desc())
        .limit(min(int(args.get("limit", MAX_LIST_ROWS)), MAX_LIST_ROWS))
    )
    if args.get("equipment_id") is not None:
        query = query.where(Intervention.equipment_id == args["equipment_id"])
    if args.get("line_id") is not None:
        query = query.where(Equipment.line_id == args["line_id"])
    if args.get("project_id") is not None:
        query = query.where(Line.project_id == args["project_id"])
    if args.get("failure_type"):
        query = query.where(Intervention.failure_type == args["failure_type"])
    rows = list(db.scalars(query).unique())
    return {"period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
            "interventions": [_iv_brief(iv) for iv in rows]}


def get_intervention_detail(db: Session, **args) -> dict:
    iv = db.scalar(
        select(Intervention)
        .options(
            joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
            joinedload(Intervention.technician),
            selectinload(Intervention.segments),
            selectinload(Intervention.parts),
        )
        .where(Intervention.id == int(args["intervention_id"]))
    )
    if iv is None:
        return {"error": f"No intervention with id {args['intervention_id']}"}
    out = _iv_brief(iv)
    out["stop_time"] = iv.stop_time.isoformat()
    out["end_time"] = iv.end_time.isoformat() if iv.end_time else None
    out["pause_minutes"] = round(iv.pause_seconds / 60, 1) if iv.pause_seconds else 0
    out["work_segments"] = [
        {"technician_id": s.technician_id, "minutes": round(s.seconds / 60, 1) if s.seconds else None}
        for s in iv.segments
    ]
    return out


# --------------------------------------------------------------- RAG tools
def find_similar_cases(db: Session, **args) -> dict:
    return {
        "query": args.get("query", ""),
        "similar_cases": retrieval.find_similar(
            db, args.get("query", ""), top_k=int(args.get("top_k", 5)),
            equipment_id=args.get("equipment_id"), line_id=args.get("line_id"), project_id=args.get("project_id"),
        ),
    }


def cluster_failure_modes(db: Session, **args) -> dict:
    return clustering_mod.cluster_failure_modes(
        db, equipment_id=args.get("equipment_id"), line_id=args.get("line_id"),
        project_id=args.get("project_id"),
        n_clusters=int(args["n_clusters"]) if args.get("n_clusters") else None,
    )


def analyze_failure_details(db: Session, **args) -> dict:
    """Deep breakdown of every failure type into its distinct problems, each with
    frequency, repair time, downtime, affected machines, and common fixes."""
    date_from, date_to = _period(args)
    filters = [
        Intervention.status == InterventionStatus.finished,
        Intervention.date >= date_from,
        Intervention.date <= date_to,
    ]
    if args.get("project_id"):
        filters.append(Line.project_id == int(args["project_id"]))
    if args.get("line_id"):
        filters.append(Equipment.line_id == int(args["line_id"]))
    if args.get("equipment_id"):
        filters.append(Intervention.equipment_id == int(args["equipment_id"]))
    if args.get("failure_type"):
        filters.append(Intervention.failure_type == args["failure_type"])

    ivs = list(
        db.scalars(
            select(Intervention)
            .join(Equipment, Intervention.equipment_id == Equipment.id)
            .join(Line, Equipment.line_id == Line.id)
            .options(
                joinedload(Intervention.equipment).joinedload(Equipment.line),
                selectinload(Intervention.parts),
                selectinload(Intervention.segments),
            )
            .where(*filters)
            .order_by(Intervention.date.desc())
        )
    )
    if not ivs:
        return {"error": "No finished interventions found for the given filters and period."}

    from collections import defaultdict
    by_type: dict[str, list[Intervention]] = defaultdict(list)
    for iv in ivs:
        by_type[iv.failure_type or "Unknown"].append(iv)

    def _normalize(text: str) -> str:
        return " ".join(text.lower().split())

    def _problem_key(problem: str) -> str:
        norm = _normalize(problem)
        words = sorted(set(norm.split()))
        return " ".join(words) if words else norm

    failure_types = []
    for ftype, type_ivs in sorted(by_type.items(), key=lambda x: -len(x[1])):
        repairs = [iv.repair_time_seconds for iv in type_ivs if iv.repair_time_seconds]
        downtimes = [iv.downtime_seconds for iv in type_ivs if iv.downtime_seconds]
        machines = set()
        for iv in type_ivs:
            machines.add(iv.equipment.name)

        problems: dict[str, list[Intervention]] = defaultdict(list)
        for iv in type_ivs:
            key = _problem_key(iv.problem_description or "no description")
            problems[key].append(iv)

        problem_list = []
        for _key, p_ivs in sorted(problems.items(), key=lambda x: -len(x[1])):
            p_repairs = [iv.repair_time_seconds for iv in p_ivs if iv.repair_time_seconds]
            p_downtimes = [iv.downtime_seconds for iv in p_ivs if iv.downtime_seconds]
            p_machines = sorted({iv.equipment.name for iv in p_ivs})
            actions = defaultdict(int)
            parts_used = defaultdict(float)
            for iv in p_ivs:
                if iv.action_taken:
                    actions[_normalize(iv.action_taken)] += 1
                for p in iv.parts:
                    parts_used[p.part_name] += float(p.quantity)
            problem_list.append({
                "description": (p_ivs[0].problem_description or "no description")[:TEXT_TRUNCATE],
                "occurrences": len(p_ivs),
                "avg_repair_minutes": round(sum(p_repairs) / len(p_repairs) / 60, 1) if p_repairs else None,
                "avg_downtime_minutes": round(sum(p_downtimes) / len(p_downtimes) / 60, 1) if p_downtimes else None,
                "total_downtime_hours": round(sum(p_downtimes) / 3600, 1) if p_downtimes else 0,
                "machines_affected": p_machines[:8],
                "common_actions": sorted(
                    ({"action": a[:TEXT_TRUNCATE], "times": c} for a, c in actions.items()),
                    key=lambda x: -x["times"],
                )[:5],
                "parts_consumed": sorted(
                    ({"part": p, "total_qty": round(q, 1)} for p, q in parts_used.items()),
                    key=lambda x: -x["total_qty"],
                )[:5],
            })

        failure_types.append({
            "failure_type": ftype,
            "total_interventions": len(type_ivs),
            "avg_repair_minutes": round(sum(repairs) / len(repairs) / 60, 1) if repairs else None,
            "avg_downtime_minutes": round(sum(downtimes) / len(downtimes) / 60, 1) if downtimes else None,
            "total_downtime_hours": round(sum(downtimes) / 3600, 1) if downtimes else 0,
            "machines_affected": len(machines),
            "distinct_problems": len(problem_list),
            "problems": problem_list[:10],
        })

    return {
        "period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
        "total_interventions": len(ivs),
        "failure_types_analyzed": len(failure_types),
        "failure_types": failure_types,
    }


# --------------------------------------------------------- predictive tool
def get_current_risks(db: Session, **args) -> dict:
    result = list_predictions(None, db)
    top = int(args.get("top", 10))
    return {
        "scored_at": result.run_date.isoformat() if result.run_date else None,
        "horizon_days": result.horizon_days,
        "red": result.red, "orange": result.orange, "green": result.green,
        "top_risks": [p.model_dump() for p in result.predictions[:top]],
    }


# --------------------------------------------------------- technician tool
def get_technician_stats(db: Session, **args) -> dict:
    q = (args.get("name") or "").strip().lower()
    user = next(
        (u for u in db.scalars(select(User))
         if q and (q in u.full_name.lower() or (u.matricule and q == u.matricule.lower()))),
        None,
    )
    if user is None:
        return {"error": f"No technician matching '{args.get('name')}'",
                "known_technicians": [u.full_name for u in db.scalars(select(User).where(User.is_active.is_(True)))][:30]}
    date_from, date_to = _period(args)
    ivs = list(
        db.scalars(
            select(Intervention)
            .options(
                joinedload(Intervention.equipment).joinedload(Equipment.line),
                # segments: repair_time_seconds is aggregated below.
                selectinload(Intervention.segments),
            )
            .where(
                Intervention.technician_id == user.id,
                Intervention.status == InterventionStatus.finished,
                Intervention.date >= date_from,
                Intervention.date <= date_to,
            )
        )
    )
    repairs = [iv.repair_time_seconds for iv in ivs if iv.repair_time_seconds]
    machines: dict[str, int] = {}
    for iv in ivs:
        machines[iv.equipment.name] = machines.get(iv.equipment.name, 0) + 1
    return {
        "technician": user.full_name,
        "matricule": user.matricule,
        "period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
        "interventions": len(ivs),
        "avg_repair_minutes": round(sum(repairs) / len(repairs) / 60, 1) if repairs else None,
        "total_repair_hours": round(sum(repairs) / 3600, 1) if repairs else 0,
        "machines_worked_on": sorted(
            ({"machine": m, "count": c} for m, c in machines.items()), key=lambda x: x["count"], reverse=True
        )[:10],
    }


# ------------------------------------------------------------ the registry
# Descriptions are terse on purpose: the full tool schema is resent on EVERY
# agent round and counts against the per-minute token budget. The shared
# filter/period props carry NO description — their meaning and defaults are
# stated once in the system prompt instead of ~10 times here.
_INT = {"type": "integer"}
_STR = {"type": "string"}
_SCOPE_PROPS = {"project_id": _INT, "line_id": _INT, "equipment_id": _INT}
_PERIOD_PROPS = {"date_from": _STR, "date_to": _STR}


def _spec(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required or []},
        },
    }


TOOLS: list[dict[str, Any]] = [
    _spec("get_kpi_summary",
          "KPIs (MTTR, MTBF, availability, downtime rate) per project/line/machine, as on the dashboard.",
          {**_PERIOD_PROPS, "group_by": {"type": "string", "enum": ["project", "line", "equipment"]}, **_SCOPE_PROPS}),
    _spec("get_weekly_trend", "KPIs week by week over the last N ISO weeks (default 12).",
          {"weeks": _INT, **_SCOPE_PROPS}),
    _spec("compare_periods", "Compare KPIs of two date ranges: 'why is this week worse than last'.",
          {"period_a_from": _STR, "period_a_to": _STR, "period_b_from": _STR, "period_b_to": _STR, **_SCOPE_PROPS},
          required=["period_a_from", "period_a_to", "period_b_from", "period_b_to"]),
    _spec("get_pareto", "Machines ranked by total downtime (worst offenders).",
          {**_PERIOD_PROPS, "top": _INT, "project_id": _INT, "line_id": _INT}),
    _spec("get_failure_type_breakdown", "Interventions and downtime hours per failure category.",
          {**_PERIOD_PROPS, "project_id": _INT, "line_id": _INT}),
    _spec("get_parts_usage", "Spare parts consumed (quantity, interventions).",
          {**_PERIOD_PROPS, "top": _INT, **_SCOPE_PROPS}),
    _spec("get_parts_by_equipment", "Which machines consume the most spare parts.",
          {**_PERIOD_PROPS, "top": _INT, "project_id": _INT, "line_id": _INT}),
    _spec("get_plant_summary",
          "Whole-plant totals AND a per-project breakdown (names, IDs, line/equipment/intervention counts). "
          "The only correct tool for a count or 'list all projects' question — never infer a total from find_equipment.",
          {}),
    _spec("find_equipment", "Machine lookup by partial name, serial, line name or project name -> equipment_id. Capped list, not a count tool.",
          {"name": _STR}),
    _spec("get_machine_profile", "One machine: identity, shifts, lifetime stats, top failure types and parts.",
          {"equipment_id": _INT}, required=["equipment_id"]),
    _spec("list_interventions", "Recent interventions with problem/action text and parts.",
          {**_PERIOD_PROPS, **_SCOPE_PROPS, "failure_type": _STR, "limit": _INT}),
    _spec("get_intervention_detail", "One intervention in full: timestamps, segments, pause, parts.",
          {"intervention_id": _INT}, required=["intervention_id"]),
    _spec("find_similar_cases",
          "RAG: past cases like a problem description, with the action that FIXED each. Main diagnosis tool.",
          {"query": _STR, "top_k": _INT, **_SCOPE_PROPS}, required=["query"]),
    _spec("cluster_failure_modes",
          "Recurring failure modes of a scope (terms, cases, downtime): 'what usually goes wrong with X'.",
          {**_SCOPE_PROPS, "n_clusters": _INT}),
    _spec("analyze_failure_details",
          "Deep breakdown of each failure type into its distinct problems with frequency, avg repair/downtime, "
          "affected machines, common actions taken, and parts consumed. The go-to tool for 'what are the specific "
          "problems behind Mechanical failures' or 'give me a detailed failure report'.",
          {**_PERIOD_PROPS, **_SCOPE_PROPS, "failure_type": _STR}),
    _spec("get_current_risks", "Predictive risk ranking: machines likely to fail next, with why-factors.",
          {"top": _INT}),
    _spec("get_technician_stats", "A technician's interventions, average repair time, machines worked on.",
          {"name": _STR, **_PERIOD_PROPS}, required=["name"]),
]

_IMPLEMENTATIONS: dict[str, Callable[..., dict]] = {
    "get_kpi_summary": get_kpi_summary,
    "get_weekly_trend": get_weekly_trend,
    "compare_periods": compare_periods,
    "get_pareto": get_pareto,
    "get_failure_type_breakdown": get_failure_type_breakdown,
    "get_parts_usage": get_parts_usage,
    "get_parts_by_equipment": get_parts_by_equipment,
    "get_plant_summary": get_plant_summary,
    "find_equipment": find_equipment,
    "get_machine_profile": get_machine_profile,
    "list_interventions": list_interventions_tool,
    "get_intervention_detail": get_intervention_detail,
    "find_similar_cases": find_similar_cases,
    "cluster_failure_modes": cluster_failure_modes,
    "analyze_failure_details": analyze_failure_details,
    "get_current_risks": get_current_risks,
    "get_technician_stats": get_technician_stats,
}


def execute_tool(db: Session, name: str, args: dict) -> dict:
    """Run one tool. Errors come back as data so the model can recover
    (ask differently, try another tool) instead of the whole chat failing."""
    fn = _IMPLEMENTATIONS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'"}
    try:
        return fn(db, **args)
    except Exception as exc:  # bad args from the model, empty data, etc.
        return {"error": f"{exc.__class__.__name__}: {exc}"}
