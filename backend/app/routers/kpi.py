# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Admin KPI dashboards: summary per equipment/line/project, Pareto, weekly
trend (from the kpi_weekly materialized view) and failure-type breakdown.

Availability here is measured against PLANNED shift time (n_shift x h_shift),
not sensor-measured runtime — an approximation, flagged in the UI.
"""
from datetime import date as date_type, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import joinedload, selectinload

from ..deps import AdminUser, DbSession
from ..kpi import compute_kpis, operating_hours
from ..models import (
    Equipment,
    Intervention,
    InterventionPart,
    InterventionStatus,
    KpiTarget,
    Line,
    Project,
    TargetScope,
)
from ..schemas import (
    FailureTypeRow,
    KpiRow,
    KpiTargetIn,
    KpiTargetOut,
    ParetoRow,
    PartsByEquipmentRow,
    PartUsageRow,
    TrendRow,
)

router = APIRouter(prefix="/api/kpi", tags=["kpi"])


# ---------- Period handling ----------
def _iso_week_bounds(year: int, cw: int) -> tuple[date_type, date_type]:
    monday = date_type.fromisocalendar(year, cw, 1)
    return monday, monday + timedelta(days=6)


def _resolve_period(
    year: int | None, cw: int | None, date_from: date_type | None, date_to: date_type | None
) -> tuple[date_type, date_type]:
    """Selected period; defaults to the current ISO week."""
    if cw is not None:
        y = year or datetime.now(timezone.utc).date().isocalendar().year
        try:
            return _iso_week_bounds(y, cw)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid calendar week {cw} for {y}")
    if date_from and date_to:
        if date_to < date_from:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "date_to is before date_from")
        return date_from, date_to
    today = datetime.now(timezone.utc).date()
    iso = today.isocalendar()
    return _iso_week_bounds(iso.year, iso.week)


# ---------- Target resolution (most specific scope wins) ----------
def _load_targets(db) -> dict[tuple[str, int | None], KpiTarget]:
    return {(t.scope_type.value, t.scope_id): t for t in db.scalars(select(KpiTarget))}


def _resolve_target(
    targets: dict, chain: list[tuple[str, int | None]]
) -> KpiTarget | None:
    """chain = [(scope_type, id), ...] from most to least specific, ending with global."""
    for key in chain:
        if key in targets:
            return targets[key]
    return targets.get(("global", None))


def _apply_target(row: KpiRow, target: KpiTarget | None) -> KpiRow:
    if target is not None:
        row.availability_target = float(target.availability_target) if target.availability_target is not None else None
        row.mttr_target_minutes = float(target.mttr_target_minutes) if target.mttr_target_minutes is not None else None
        row.mtbf_target_hours = float(target.mtbf_target_hours) if target.mtbf_target_hours is not None else None
        row.downtime_rate_target = float(target.downtime_rate_target) if target.downtime_rate_target is not None else None
    return row


# ---------- Shared query helpers ----------
def _finished_interventions(
    db, start: date_type, end: date_type, project_id, line_id, equipment_id, *, with_segments: bool = False
):
    """Finished interventions in a period, scoped.

    `with_segments` is NOT cosmetic: `Intervention.repair_time_seconds` walks
    `iv.segments`, which is a lazy relationship. Touching it on a list loaded
    without this flag fires one SELECT per intervention — the classic N+1. It
    cost 8.5 s on a 69-row dashboard (one ~123 ms round trip per row) while
    /pareto, which reads only the already-loaded timestamps, returned the same
    rows in 995 ms. Pass it only where repair time is actually read, so the
    endpoints that don't need segments don't pay for the extra query.
    """
    query = (
        select(Intervention)
        .options(joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project))
        .join(Intervention.equipment)
        .join(Equipment.line)
        .where(
            Intervention.status == InterventionStatus.finished,
            Intervention.date >= start,
            Intervention.date <= end,
        )
    )
    if with_segments:
        query = query.options(selectinload(Intervention.segments))
    if equipment_id is not None:
        query = query.where(Intervention.equipment_id == equipment_id)
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)
    return list(db.scalars(query).unique())


def _scoped_equipment(db, project_id, line_id, equipment_id) -> list[Equipment]:
    query = (
        select(Equipment)
        .options(joinedload(Equipment.line).joinedload(Line.project))
        .join(Equipment.line)
        .where(Equipment.is_active.is_(True))
    )
    if equipment_id is not None:
        query = query.where(Equipment.id == equipment_id)
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)
    return list(db.scalars(query).unique())


@router.get("/summary", response_model=list[KpiRow])
def kpi_summary(
    _: AdminUser,
    db: DbSession,
    group_by: str = "equipment",  # equipment | line | project
    year: int | None = None,
    cw: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    project_id: int | None = None,
    line_id: int | None = None,
    equipment_id: int | None = None,
) -> list[KpiRow]:
    if group_by not in ("equipment", "line", "project"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "group_by must be equipment, line or project")

    start, end = _resolve_period(year, cw, date_from, date_to)
    days = (end - start).days + 1
    # with_segments: this endpoint reads repair_time_seconds below (see the helper).
    # TODO(scale): this still pulls every intervention into Python to sum it — fine
    # at thousands of rows, not at hundreds of thousands. The permanent fix is to
    # aggregate in SQL (SUM/COUNT grouped by scope), the way kpi_weekly already
    # does for the trend endpoint. Revisit when a single period exceeds ~50k rows.
    interventions = _finished_interventions(
        db, start, end, project_id, line_id, equipment_id, with_segments=True
    )
    machines = _scoped_equipment(db, project_id, line_id, equipment_id)
    targets = _load_targets(db)

    # Group machines (for planned operating hours) and interventions per scope key.
    def group_key(eq: Equipment) -> tuple[int, str, list]:
        if group_by == "equipment":
            chain = [
                ("equipment", eq.id),
                ("line", eq.line_id),
                ("project", eq.line.project_id),
            ]
            return eq.id, f"{eq.name} ({eq.line.name})", chain
        if group_by == "line":
            return eq.line_id, f"{eq.line.name} ({eq.line.project.name})", [
                ("line", eq.line_id),
                ("project", eq.line.project_id),
            ]
        return eq.line.project_id, eq.line.project.name, [("project", eq.line.project_id)]

    groups: dict[int, dict] = {}
    for eq in machines:
        key, name, chain = group_key(eq)
        group = groups.setdefault(
            key, {"name": name, "chain": chain, "operating": 0.0, "n": 0, "repair": 0.0, "down": 0.0}
        )
        group["operating"] += operating_hours(eq.n_shift, float(eq.h_shift), days)

    for iv in interventions:
        key, name, chain = group_key(iv.equipment)
        group = groups.setdefault(
            key, {"name": name, "chain": chain, "operating": 0.0, "n": 0, "repair": 0.0, "down": 0.0}
        )
        group["n"] += 1
        group["repair"] += iv.repair_time_seconds or 0.0
        group["down"] += iv.downtime_seconds or 0.0

    rows: list[KpiRow] = []
    for key, g in sorted(groups.items(), key=lambda kv: kv[1]["name"]):
        result = compute_kpis(g["n"], g["repair"], g["down"], g["operating"])
        row = KpiRow(
            scope_type=group_by,
            scope_id=key,
            scope_name=g["name"],
            interventions=result.interventions,
            operating_hours=round(result.operating_hours, 2),
            mttr_minutes=round(result.mttr_minutes, 1) if result.mttr_minutes is not None else None,
            mtbf_hours=round(result.mtbf_hours, 2) if result.mtbf_hours is not None else None,
            availability_pct=round(result.availability_pct, 2) if result.availability_pct is not None else None,
            downtime_hours=round(result.downtime_hours, 2),
            downtime_rate_pct=round(result.downtime_rate_pct, 2) if result.downtime_rate_pct is not None else None,
        )
        rows.append(_apply_target(row, _resolve_target(targets, g["chain"])))
    return rows


@router.get("/pareto", response_model=list[ParetoRow])
def pareto(
    _: AdminUser,
    db: DbSession,
    year: int | None = None,
    cw: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    project_id: int | None = None,
    line_id: int | None = None,
    top: int = 10,
) -> list[ParetoRow]:
    """Machines causing the most downtime in the period."""
    start, end = _resolve_period(year, cw, date_from, date_to)
    interventions = _finished_interventions(db, start, end, project_id, line_id, None)

    per_equipment: dict[int, ParetoRow] = {}
    for iv in interventions:
        row = per_equipment.setdefault(
            iv.equipment_id,
            ParetoRow(
                equipment_id=iv.equipment_id,
                equipment_name=iv.equipment.name,
                line_name=iv.equipment.line.name,
                downtime_hours=0.0,
            ),
        )
        row.downtime_hours += (iv.downtime_seconds or 0.0) / 3600.0
    result = sorted(per_equipment.values(), key=lambda r: r.downtime_hours, reverse=True)[: max(1, min(top, 50))]
    for r in result:
        r.downtime_hours = round(r.downtime_hours, 2)
    return result


@router.get("/trend", response_model=list[TrendRow])
def weekly_trend(
    _: AdminUser,
    db: DbSession,
    weeks: int = 12,
    project_id: int | None = None,
    line_id: int | None = None,
    equipment_id: int | None = None,
) -> list[TrendRow]:
    """KPI trend over the last N ISO weeks, served by the kpi_weekly
    materialized view (fast path; raw tables remain the source of truth)."""
    machines = _scoped_equipment(db, project_id, line_id, equipment_id)
    if not machines:
        return []
    ids = [eq.id for eq in machines]
    weekly_operating = sum(operating_hours(eq.n_shift, float(eq.h_shift), 7) for eq in machines)

    rows = db.execute(
        text(
            """
            SELECT year, cw,
                   SUM(interventions) AS n,
                   SUM(repair_seconds) AS repair_seconds,
                   SUM(downtime_seconds) AS downtime_seconds
            FROM kpi_weekly
            WHERE equipment_id = ANY(:ids)
            GROUP BY year, cw
            ORDER BY year DESC, cw DESC
            LIMIT :weeks
            """
        ),
        {"ids": ids, "weeks": max(1, min(weeks, 104))},
    ).all()

    trend: list[TrendRow] = []
    for year, cw, n, repair_s, down_s in reversed(rows):
        result = compute_kpis(int(n), float(repair_s), float(down_s), weekly_operating)
        trend.append(
            TrendRow(
                year=int(year),
                cw=int(cw),
                interventions=result.interventions,
                mttr_minutes=round(result.mttr_minutes, 1) if result.mttr_minutes is not None else None,
                mtbf_hours=round(result.mtbf_hours, 2) if result.mtbf_hours is not None else None,
                availability_pct=round(result.availability_pct, 2) if result.availability_pct is not None else None,
                downtime_hours=round(result.downtime_hours, 2),
            )
        )
    return trend


@router.get("/failure-types", response_model=list[FailureTypeRow])
def failure_type_breakdown(
    _: AdminUser,
    db: DbSession,
    year: int | None = None,
    cw: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    project_id: int | None = None,
    line_id: int | None = None,
) -> list[FailureTypeRow]:
    start, end = _resolve_period(year, cw, date_from, date_to)
    interventions = _finished_interventions(db, start, end, project_id, line_id, None)

    per_type: dict[str, FailureTypeRow] = {}
    for iv in interventions:
        row = per_type.setdefault(
            iv.failure_type, FailureTypeRow(failure_type=iv.failure_type, count=0, downtime_hours=0.0)
        )
        row.count += 1
        row.downtime_hours += (iv.downtime_seconds or 0.0) / 3600.0
    result = sorted(per_type.values(), key=lambda r: r.count, reverse=True)
    for r in result:
        r.downtime_hours = round(r.downtime_hours, 2)
    return result


@router.get("/parts", response_model=list[PartUsageRow])
def parts_usage(
    _: AdminUser,
    db: DbSession,
    year: int | None = None,
    cw: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    project_id: int | None = None,
    line_id: int | None = None,
    equipment_id: int | None = None,
    top: int = 15,
) -> list[PartUsageRow]:
    """Spare-parts usage in the period: total quantity consumed and how many
    interventions used each part. This is a consumption log, not stock levels."""
    start, end = _resolve_period(year, cw, date_from, date_to)
    query = (
        select(InterventionPart, Intervention.id)
        .join(Intervention, InterventionPart.intervention_id == Intervention.id)
        .join(Equipment, Intervention.equipment_id == Equipment.id)
        .join(Line, Equipment.line_id == Line.id)
        .where(
            Intervention.status == InterventionStatus.finished,
            Intervention.date >= start,
            Intervention.date <= end,
        )
    )
    if equipment_id is not None:
        query = query.where(Intervention.equipment_id == equipment_id)
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)

    agg: dict[str, dict] = {}
    for part, iv_id in db.execute(query):
        # Case-insensitive grouping so "Fuse" and "fuse" count together, but
        # keep the first-seen spelling as the display label.
        key = part.part_name.strip().lower()
        row = agg.setdefault(key, {"label": part.part_name.strip(), "qty": 0.0, "ivs": set()})
        row["qty"] += float(part.quantity)
        row["ivs"].add(iv_id)

    rows = [
        PartUsageRow(part_name=v["label"], total_quantity=round(v["qty"], 2), interventions=len(v["ivs"]))
        for v in agg.values()
    ]
    rows.sort(key=lambda r: (r.total_quantity, r.interventions), reverse=True)
    return rows[: max(1, min(top, 100))]


@router.get("/parts-by-equipment", response_model=list[PartsByEquipmentRow])
def parts_by_equipment(
    _: AdminUser,
    db: DbSession,
    year: int | None = None,
    cw: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    project_id: int | None = None,
    line_id: int | None = None,
    top: int = 15,
) -> list[PartsByEquipmentRow]:
    """Spare-parts consumption aggregated to the MACHINE level (scale-safe).

    Parts link to equipment through their intervention:
        InterventionPart -> Intervention -> Equipment
    We aggregate up to equipment (~100 rows max) instead of listing thousands of
    individual parts, then return the top machines by quantity consumed. Drill
    into one machine's parts with GET /parts?equipment_id=...
    """
    start, end = _resolve_period(year, cw, date_from, date_to)
    query = (
        select(InterventionPart, Intervention.id, Equipment.id, Equipment.name, Line.name)
        .join(Intervention, InterventionPart.intervention_id == Intervention.id)
        .join(Equipment, Intervention.equipment_id == Equipment.id)
        .join(Line, Equipment.line_id == Line.id)
        .where(
            Intervention.status == InterventionStatus.finished,
            Intervention.date >= start,
            Intervention.date <= end,
        )
    )
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)

    agg: dict[int, dict] = {}
    for part, iv_id, eq_id, eq_name, line_name in db.execute(query):
        row = agg.setdefault(
            eq_id,
            {"name": eq_name, "line": line_name, "qty": 0.0, "parts": set(), "ivs": set()},
        )
        row["qty"] += float(part.quantity)
        row["parts"].add(part.part_name.strip().lower())
        row["ivs"].add(iv_id)

    rows = [
        PartsByEquipmentRow(
            equipment_id=eq_id,
            equipment_name=v["name"],
            line_name=v["line"],
            total_quantity=round(v["qty"], 2),
            distinct_parts=len(v["parts"]),
            interventions=len(v["ivs"]),
        )
        for eq_id, v in agg.items()
    ]
    rows.sort(key=lambda r: (r.total_quantity, r.distinct_parts), reverse=True)
    return rows[: max(1, min(top, 100))]


# ---------- Targets ----------
@router.get("/targets", response_model=list[KpiTargetOut])
def list_targets(_: AdminUser, db: DbSession) -> list[KpiTarget]:
    return list(db.scalars(select(KpiTarget).order_by(KpiTarget.scope_type, KpiTarget.scope_id)))


@router.put("/targets", response_model=KpiTargetOut)
def upsert_target(payload: KpiTargetIn, _: AdminUser, db: DbSession) -> KpiTarget:
    if payload.scope_type != TargetScope.global_ and payload.scope_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "scope_id is required for non-global targets")
    scope_id = None if payload.scope_type == TargetScope.global_ else payload.scope_id

    # Validate the referenced scope exists.
    model = {TargetScope.project: Project, TargetScope.line: Line, TargetScope.equipment: Equipment}.get(
        payload.scope_type
    )
    if model is not None and db.get(model, scope_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{payload.scope_type.value} {scope_id} not found")

    target = db.scalar(
        select(KpiTarget).where(KpiTarget.scope_type == payload.scope_type, KpiTarget.scope_id == scope_id)
    )
    if target is None:
        target = KpiTarget(scope_type=payload.scope_type, scope_id=scope_id)
        db.add(target)
    target.availability_target = payload.availability_target
    target.mttr_target_minutes = payload.mttr_target_minutes
    target.mtbf_target_hours = payload.mtbf_target_hours
    target.downtime_rate_target = payload.downtime_rate_target
    db.commit()
    db.refresh(target)
    return target


@router.delete("/targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_target(target_id: int, _: AdminUser, db: DbSession) -> None:
    target = db.get(KpiTarget, target_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Target not found")
    db.delete(target)
    db.commit()
