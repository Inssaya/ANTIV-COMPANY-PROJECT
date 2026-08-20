# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Interventions + the server-authoritative chronometer + shift hand-over.

Chronometer contract (crash-proof by design):
- "Start Repair" (POST /start) persists start_time = server now() and
  status = in_progress immediately, and opens the first WORK SEGMENT for the
  technician. Repair state NEVER lives only in the browser.
- The UI derives elapsed time as (now - segment.started_at); on any reload the
  client calls GET /me/active and resumes from the stored segment.

Shift hand-over (one continuous breakdown, several technicians):
- An intervention has one or more WORK SEGMENTS, each a single technician's
  continuous hands-on stretch.
- "Hand over" (POST /{id}/handover) closes the current segment and leaves the
  intervention in_progress with active_technician_id = NULL — it now shows up in
  the "waiting to be taken over" list (the notification bell).
- "Take over" (POST /{id}/takeover) opens a new segment for the taking
  technician. The gap between segments is PAUSE time (machine waiting).
- "Finish" closes the open segment and sets end_time / status = finished.

KPI consequences (see models.Intervention):
- downtime = end_time - stop_time  → ONE failure for MTBF (unchanged).
- repair_time = Σ segment durations → real hands-on time (excludes pauses).
- pause_time = gaps between segments.

At most one OPEN segment per technician is enforced by a partial unique DB
index (concurrent-safe), replacing the old "one in-progress per technician".
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from ..audit import record_changes
from ..config import get_settings
from ..deps import AdminUser, CurrentUser, DbSession
from ..models import (
    Equipment,
    FailureType,
    Intervention,
    InterventionAudit,
    InterventionKind,
    InterventionPart,
    InterventionSegment,
    InterventionStatus,
    Line,
    User,
    UserRole,
)
from ..schemas import (
    AuditOut,
    InterventionFinish,
    InterventionOut,
    InterventionStart,
    InterventionUpdate,
    ManualInterventionCreate,
    PartInput,
    TechnicianOption,
)

router = APIRouter(prefix="/api/interventions", tags=["interventions"])

_LOAD_RELATED = (
    joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
    joinedload(Intervention.technician),
    joinedload(Intervention.active_technician),
    # Collections via selectinload (separate queries) — avoids a cartesian
    # product between segments × parts that would drop/duplicate rows.
    selectinload(Intervention.segments).joinedload(InterventionSegment.technician),
    selectinload(Intervention.parts),
)


def to_out(iv: Intervention) -> InterventionOut:
    out = InterventionOut.model_validate(iv)
    out.equipment_name = iv.equipment.name
    out.line_name = iv.equipment.line.name
    out.project_name = iv.equipment.line.project.name
    out.technician_name = iv.technician.full_name
    out.active_technician_name = iv.active_technician.full_name if iv.active_technician else None
    out.waiting_takeover = iv.status == InterventionStatus.in_progress and iv.active_technician_id is None
    for seg in out.segments:
        match = next((s for s in iv.segments if s.id == seg.id), None)
        seg.technician_name = match.technician.full_name if match and match.technician else ""
    return out


def _reload(db, intervention_id: int) -> Intervention:
    # Expire cached state first so freshly added/removed segments and parts are
    # re-read (a session with expire_on_commit=False would otherwise return the
    # stale collections held in the identity map).
    db.expire_all()
    return db.scalar(select(Intervention).options(*_LOAD_RELATED).where(Intervention.id == intervention_id))


def _local_date_and_cw(moment: datetime) -> tuple:
    """Date + ISO calendar week of `moment` in the plant's local timezone."""
    local = moment.astimezone(ZoneInfo(get_settings().local_timezone))
    return local.date(), local.date().isocalendar().week


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Timestamps must include a timezone")
    return dt.astimezone(timezone.utc)


def _validate_ordering(stop: datetime, start: datetime | None, end: datetime | None) -> None:
    if start is not None and start < stop:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "start_time cannot be before stop_time")
    if end is not None and start is not None and end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "end_time cannot be before start_time")


def _validate_failure_type(db, value: str) -> None:
    """Type must be one of the admin-managed active categories (failure_types
    table). Only the short Type is constrained — cause and action stay free text."""
    failure_type = db.scalar(select(FailureType).where(FailureType.name == value))
    if failure_type is None or not failure_type.is_active:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"failure_type {value!r} is not an active failure type",
        )


def _open_segment_for(db, technician_id: int) -> InterventionSegment | None:
    return db.scalar(
        select(InterventionSegment).where(
            InterventionSegment.technician_id == technician_id,
            InterventionSegment.ended_at.is_(None),
        )
    )


def _guard_no_open_segment(db, technician_id: int) -> None:
    """A technician may hold only one open segment at a time."""
    open_seg = _open_segment_for(db, technician_id)
    if open_seg is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You are already working on intervention #{open_seg.intervention_id}. "
            "Finish or hand it over first.",
        )


def _replace_parts(db, iv: Intervention, parts: list[PartInput]) -> None:
    for existing in list(iv.parts):
        db.delete(existing)
    for p in parts:
        db.add(InterventionPart(intervention_id=iv.id, part_name=p.part_name.strip(), quantity=p.quantity))


@router.get("/failure-types")
def failure_types(_: CurrentUser, db: DbSession) -> list[str]:
    """Active category names for the technician dropdown."""
    return list(
        db.scalars(select(FailureType.name).where(FailureType.is_active.is_(True)).order_by(FailureType.name))
    )


@router.get("/technicians", response_model=list[TechnicianOption])
def technician_options(_: CurrentUser, db: DbSession) -> list[User]:
    """Active users for the manual-entry 'who worked' picker. Available to any
    authenticated user (technicians need it too); returns only id/name/matricule
    so no email/role is exposed to non-admins."""
    return list(
        db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name))
    )


@router.post("/start", response_model=InterventionOut, status_code=status.HTTP_201_CREATED)
def start_repair(payload: InterventionStart, user: CurrentUser, db: DbSession) -> InterventionOut:
    """'Start Repair' button: persist the intervention with server-side start_time
    and open the first work segment for this technician."""
    equipment = db.get(Equipment, payload.equipment_id)
    if equipment is None or not equipment.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found or inactive")
    _validate_failure_type(db, payload.failure_type)
    _guard_no_open_segment(db, user.id)

    now = datetime.now(timezone.utc)
    stop_time = _ensure_utc(payload.stop_time)
    if stop_time > now:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Stop time cannot be in the future")
    date, cw = _local_date_and_cw(stop_time)

    iv = Intervention(
        equipment_id=equipment.id,
        technician_id=user.id,
        active_technician_id=user.id,
        cw=cw,
        date=date,
        stop_time=stop_time,
        start_time=now,  # server-authoritative: the client clock is never trusted
        end_time=None,
        status=InterventionStatus.in_progress,
        problem_description=payload.problem_description,
        failure_type=payload.failure_type,
        kind=payload.kind,
    )
    db.add(iv)
    db.flush()
    db.add(InterventionSegment(intervention_id=iv.id, technician_id=user.id, started_at=now))
    try:
        db.commit()
    except IntegrityError:
        # Lost a race: this technician already had an open segment.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a repair in progress")
    return to_out(_reload(db, iv.id))


@router.post("/manual", response_model=InterventionOut, status_code=status.HTTP_201_CREATED)
def create_manual(payload: ManualInterventionCreate, user: CurrentUser, db: DbSession) -> InterventionOut:
    """Bulk / manual entry of a COMPLETED intervention (no live chronometer).

    The operator types the machine, times, the technician(s) who worked and
    their windows, the cause and the parts. Each technician becomes a closed
    work segment, so repair time (Σ segments), pause time (gaps) and the
    per-technician contribution are derived exactly as for a live hand-over.
    Available to technicians and admins alike.
    """
    equipment = db.get(Equipment, payload.equipment_id)
    if equipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found")
    _validate_failure_type(db, payload.failure_type)

    stop_time = _ensure_utc(payload.stop_time)
    now = datetime.now(timezone.utc)

    # Validate every technician window and collect the segments.
    segments: list[tuple[int, datetime, datetime]] = []
    for seg in payload.technicians:
        if db.get(User, seg.technician_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Technician {seg.technician_id} not found")
        started = _ensure_utc(seg.started_at)
        ended = _ensure_utc(seg.ended_at)
        if ended <= started:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Each technician's end must be after their start")
        if started < stop_time:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "A repair window starts before the machine stopped"
            )
        segments.append((seg.technician_id, started, ended))

    start_time = min(s[1] for s in segments)   # first repair start
    end_time = max(s[2] for s in segments)     # last repair finish
    if end_time > now:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The intervention cannot end in the future")

    date, cw = _local_date_and_cw(stop_time)
    iv = Intervention(
        equipment_id=equipment.id,
        technician_id=segments[0][0],  # first worker = the "opener"
        active_technician_id=None,     # already finished, nobody active
        cw=cw,
        date=date,
        stop_time=stop_time,
        start_time=start_time,
        end_time=end_time,
        status=InterventionStatus.finished,
        problem_description=payload.problem_description,
        action_taken=payload.action_taken,
        failure_type=payload.failure_type,
        kind=payload.kind,
    )
    db.add(iv)
    db.flush()
    for tech_id, started, ended in segments:
        db.add(InterventionSegment(intervention_id=iv.id, technician_id=tech_id, started_at=started, ended_at=ended))
    if payload.parts:
        _replace_parts(db, iv, payload.parts)
    db.commit()
    return to_out(_reload(db, iv.id))


@router.get("/me/active", response_model=InterventionOut | None)
def my_active(user: CurrentUser, db: DbSession) -> InterventionOut | None:
    """Called on app load so the chronometer resumes after logout/crash/battery
    death. Returns the intervention whose OPEN segment belongs to this user."""
    open_seg = _open_segment_for(db, user.id)
    if open_seg is None:
        return None
    return to_out(_reload(db, open_seg.intervention_id))


# Backwards-compatible alias for the previous endpoint name.
@router.get("/me/in-progress", response_model=InterventionOut | None)
def my_in_progress(user: CurrentUser, db: DbSession) -> InterventionOut | None:
    return my_active(user, db)


@router.get("/waiting", response_model=list[InterventionOut])
def waiting_takeover(_: CurrentUser, db: DbSession) -> list[InterventionOut]:
    """Interventions paused mid-repair, waiting for someone to take over.
    Any technician can see these (the notification bell)."""
    rows = db.scalars(
        select(Intervention)
        .options(*_LOAD_RELATED)
        .where(
            Intervention.status == InterventionStatus.in_progress,
            Intervention.active_technician_id.is_(None),
        )
        .order_by(Intervention.stop_time.asc())
    )
    return [to_out(iv) for iv in rows.unique()]


@router.post("/{intervention_id}/handover", response_model=InterventionOut)
def handover(intervention_id: int, user: CurrentUser, db: DbSession) -> InterventionOut:
    """Close my current segment and leave the intervention waiting for takeover.
    The elapsed gap until someone takes over is counted as pause time."""
    iv = _reload(db, intervention_id)
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    if iv.status != InterventionStatus.in_progress:
        raise HTTPException(status.HTTP_409_CONFLICT, "Intervention is already finished")
    if iv.active_technician_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not the active technician on this intervention")

    open_seg = db.scalar(
        select(InterventionSegment).where(
            InterventionSegment.intervention_id == iv.id,
            InterventionSegment.ended_at.is_(None),
        )
    )
    if open_seg is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No open work segment to hand over")
    open_seg.ended_at = datetime.now(timezone.utc)
    iv.active_technician_id = None
    db.commit()
    return to_out(_reload(db, iv.id))


@router.post("/{intervention_id}/takeover", response_model=InterventionOut)
def takeover(intervention_id: int, user: CurrentUser, db: DbSession) -> InterventionOut:
    """Take over a waiting intervention: open a new work segment for me."""
    iv = _reload(db, intervention_id)
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    if iv.status != InterventionStatus.in_progress:
        raise HTTPException(status.HTTP_409_CONFLICT, "Intervention is already finished")
    if iv.active_technician_id is not None:
        who = iv.active_technician.full_name if iv.active_technician else "someone"
        raise HTTPException(status.HTTP_409_CONFLICT, f"Already being worked on by {who}")
    _guard_no_open_segment(db, user.id)

    iv.active_technician_id = user.id
    db.add(InterventionSegment(intervention_id=iv.id, technician_id=user.id, started_at=datetime.now(timezone.utc)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a repair in progress")
    return to_out(_reload(db, iv.id))


@router.post("/{intervention_id}/finish", response_model=InterventionOut)
def finish_repair(
    intervention_id: int, payload: InterventionFinish, user: CurrentUser, db: DbSession
) -> InterventionOut:
    iv = _reload(db, intervention_id)
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    if iv.status != InterventionStatus.in_progress:
        raise HTTPException(status.HTTP_409_CONFLICT, "Intervention is already finished")
    if iv.active_technician_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your intervention")

    if payload.failure_type is not None:
        _validate_failure_type(db, payload.failure_type)
        iv.failure_type = payload.failure_type
    if payload.kind is not None:
        iv.kind = payload.kind
    if payload.problem_description is not None:
        iv.problem_description = payload.problem_description
    if payload.action_taken is not None:
        iv.action_taken = payload.action_taken
    if payload.parts is not None:
        _replace_parts(db, iv, payload.parts)

    now = datetime.now(timezone.utc)
    open_seg = db.scalar(
        select(InterventionSegment).where(
            InterventionSegment.intervention_id == iv.id,
            InterventionSegment.ended_at.is_(None),
        )
    )
    if open_seg is not None:
        open_seg.ended_at = now
    iv.end_time = now
    iv.active_technician_id = None
    iv.status = InterventionStatus.finished
    db.commit()
    return to_out(_reload(db, iv.id))


@router.get("", response_model=list[InterventionOut])
def list_interventions(
    user: CurrentUser,
    db: DbSession,
    technician_id: int | None = None,
    equipment_id: int | None = None,
    line_id: int | None = None,
    project_id: int | None = None,
    cw: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    status_filter: InterventionStatus | None = None,
    kind: InterventionKind | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[InterventionOut]:
    """History listing. Technicians only ever see their own entries.

    Paginated: returns at most `limit` rows starting at `offset` (newest first),
    so the client can load 100 at a time instead of thousands at once.
    """
    query = (
        select(Intervention)
        .options(*_LOAD_RELATED)
        .join(Intervention.equipment)
        .join(Equipment.line)
        .order_by(Intervention.stop_time.desc())
        .offset(max(0, offset))
        .limit(max(1, min(limit, 500)))
    )
    if user.role != UserRole.admin:
        query = query.where(Intervention.technician_id == user.id)
    elif technician_id is not None:
        query = query.where(Intervention.technician_id == technician_id)
    if equipment_id is not None:
        query = query.where(Intervention.equipment_id == equipment_id)
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)
    if cw is not None:
        query = query.where(Intervention.cw == cw)
    if date_from:
        query = query.where(Intervention.date >= date_from)
    if date_to:
        query = query.where(Intervention.date <= date_to)
    if status_filter is not None:
        query = query.where(Intervention.status == status_filter)
    if kind is not None:
        query = query.where(Intervention.kind == kind)
    return [to_out(iv) for iv in db.scalars(query).unique()]


@router.patch("/{intervention_id}", response_model=InterventionOut)
def correct_intervention(
    intervention_id: int, payload: InterventionUpdate, user: CurrentUser, db: DbSession
) -> InterventionOut:
    """Correction of an entry. Every field change is written to the audit trail."""
    iv = _reload(db, intervention_id)
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    if iv.technician_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only correct your own interventions")

    changes: dict[str, tuple] = {}

    if payload.equipment_id is not None and payload.equipment_id != iv.equipment_id:
        equipment = db.get(Equipment, payload.equipment_id)
        if equipment is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found")
        changes["equipment_id"] = (iv.equipment_id, payload.equipment_id)
        iv.equipment_id = payload.equipment_id

    new_stop = _ensure_utc(payload.stop_time) if payload.stop_time is not None else iv.stop_time
    new_start = _ensure_utc(payload.start_time) if payload.start_time is not None else iv.start_time
    new_end = _ensure_utc(payload.end_time) if payload.end_time is not None else iv.end_time
    if iv.status == InterventionStatus.finished and new_end is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A finished intervention needs an end_time")
    _validate_ordering(new_stop, new_start, new_end)

    if new_stop != iv.stop_time:
        changes["stop_time"] = (iv.stop_time.isoformat(), new_stop.isoformat())
        iv.stop_time = new_stop
        iv.date, iv.cw = _local_date_and_cw(new_stop)  # keep derived fields consistent
    if new_start != iv.start_time:
        changes["start_time"] = (iv.start_time.isoformat() if iv.start_time else None, new_start.isoformat())
        iv.start_time = new_start
    if new_end != iv.end_time:
        changes["end_time"] = (iv.end_time.isoformat() if iv.end_time else None, new_end.isoformat())
        iv.end_time = new_end

    if payload.problem_description is not None and payload.problem_description != iv.problem_description:
        changes["problem_description"] = (iv.problem_description, payload.problem_description)
        iv.problem_description = payload.problem_description
    if payload.action_taken is not None and payload.action_taken != iv.action_taken:
        changes["action_taken"] = (iv.action_taken, payload.action_taken)
        iv.action_taken = payload.action_taken
    if payload.failure_type is not None and payload.failure_type != iv.failure_type:
        _validate_failure_type(db, payload.failure_type)
        changes["failure_type"] = (iv.failure_type, payload.failure_type)
        iv.failure_type = payload.failure_type
    if payload.kind is not None and payload.kind != iv.kind:
        changes["kind"] = (iv.kind.value, payload.kind.value)
        iv.kind = payload.kind
    if payload.parts is not None:
        before = ", ".join(f"{p.part_name}×{p.quantity}" for p in iv.parts) or "(none)"
        after = ", ".join(f"{p.part_name}×{p.quantity}" for p in payload.parts) or "(none)"
        if before != after:
            changes["parts"] = (before, after)
            _replace_parts(db, iv, payload.parts)

    record_changes(db, iv.id, user.id, changes)
    db.commit()
    return to_out(_reload(db, iv.id))


@router.get("/{intervention_id}/audit", response_model=list[AuditOut])
def audit_trail(intervention_id: int, user: CurrentUser, db: DbSession) -> list[InterventionAudit]:
    iv = db.get(Intervention, intervention_id)
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    if iv.technician_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your intervention")
    return list(
        db.scalars(
            select(InterventionAudit)
            .where(InterventionAudit.intervention_id == intervention_id)
            .order_by(InterventionAudit.changed_at.desc())
        )
    )


@router.delete("/{intervention_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_intervention(intervention_id: int, admin: AdminUser, db: DbSession) -> None:
    """Permanently delete an intervention (admin only — this is destructive).

    Segments and parts cascade via the ORM relationships; audit rows have no
    cascade, so we remove them explicitly first to satisfy the foreign key.
    """
    iv = db.get(Intervention, intervention_id)
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    db.execute(delete(InterventionAudit).where(InterventionAudit.intervention_id == intervention_id))
    db.delete(iv)  # segments + parts cascade (delete-orphan)
    db.commit()
