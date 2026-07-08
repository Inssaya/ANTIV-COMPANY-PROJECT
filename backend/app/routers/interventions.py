"""Interventions + the server-authoritative chronometer.

Chronometer contract (crash-proof by design):
- "Start Repair" (POST /start) persists start_time = server now() and
  status = in_progress immediately. Repair state NEVER lives only in the browser.
- The UI derives elapsed time as (now - start_time); on any reload the client
  calls GET /me/in-progress and resumes from the stored start_time.
- At most one in_progress intervention per technician: checked here and also
  enforced by a partial unique DB index (concurrent-safe).
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from ..audit import record_changes
from ..config import get_settings
from ..deps import CurrentUser, DbSession
from ..models import (
    Equipment,
    FailureType,
    Intervention,
    InterventionAudit,
    InterventionStatus,
    Line,
    UserRole,
)
from ..schemas import (
    AuditOut,
    InterventionFinish,
    InterventionOut,
    InterventionStart,
    InterventionUpdate,
)

router = APIRouter(prefix="/api/interventions", tags=["interventions"])

_LOAD_RELATED = (
    joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
    joinedload(Intervention.technician),
)


def to_out(iv: Intervention) -> InterventionOut:
    out = InterventionOut.model_validate(iv)
    out.equipment_name = iv.equipment.name
    out.line_name = iv.equipment.line.name
    out.project_name = iv.equipment.line.project.name
    out.technician_name = iv.technician.full_name
    return out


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


@router.get("/failure-types")
def failure_types(_: CurrentUser, db: DbSession) -> list[str]:
    """Active category names for the technician dropdown."""
    return list(
        db.scalars(select(FailureType.name).where(FailureType.is_active.is_(True)).order_by(FailureType.name))
    )


@router.post("/start", response_model=InterventionOut, status_code=status.HTTP_201_CREATED)
def start_repair(payload: InterventionStart, user: CurrentUser, db: DbSession) -> InterventionOut:
    """'Start Repair' button: persist the intervention with server-side start_time."""
    equipment = db.get(Equipment, payload.equipment_id)
    if equipment is None or not equipment.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found or inactive")
    _validate_failure_type(db, payload.failure_type)

    existing = db.scalar(
        select(Intervention).where(
            Intervention.technician_id == user.id,
            Intervention.status == InterventionStatus.in_progress,
        )
    )
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You already have intervention #{existing.id} in progress. Finish it first.",
        )

    now = datetime.now(timezone.utc)
    stop_time = _ensure_utc(payload.stop_time)
    if stop_time > now:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Stop time cannot be in the future")
    date, cw = _local_date_and_cw(stop_time)

    iv = Intervention(
        equipment_id=equipment.id,
        technician_id=user.id,
        cw=cw,
        date=date,
        stop_time=stop_time,
        start_time=now,  # server-authoritative: the client clock is never trusted
        end_time=None,
        status=InterventionStatus.in_progress,
        problem_description=payload.problem_description,
        failure_type=payload.failure_type,
    )
    db.add(iv)
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with another request from the same technician; the partial
        # unique index guarantees a single in_progress row.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an intervention in progress")
    iv = db.scalar(select(Intervention).options(*_LOAD_RELATED).where(Intervention.id == iv.id))
    return to_out(iv)


@router.get("/me/in-progress", response_model=InterventionOut | None)
def my_in_progress(user: CurrentUser, db: DbSession) -> InterventionOut | None:
    """Called on app load so the chronometer resumes after logout/crash/battery death."""
    iv = db.scalar(
        select(Intervention)
        .options(*_LOAD_RELATED)
        .where(Intervention.technician_id == user.id, Intervention.status == InterventionStatus.in_progress)
    )
    return to_out(iv) if iv else None


@router.post("/{intervention_id}/finish", response_model=InterventionOut)
def finish_repair(
    intervention_id: int, payload: InterventionFinish, user: CurrentUser, db: DbSession
) -> InterventionOut:
    iv = db.scalar(
        select(Intervention).options(*_LOAD_RELATED).where(Intervention.id == intervention_id)
    )
    if iv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Intervention not found")
    if iv.technician_id != user.id and user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your intervention")
    if iv.status != InterventionStatus.in_progress:
        raise HTTPException(status.HTTP_409_CONFLICT, "Intervention is already finished")

    if payload.failure_type is not None:
        _validate_failure_type(db, payload.failure_type)
        iv.failure_type = payload.failure_type
    if payload.problem_description is not None:
        iv.problem_description = payload.problem_description
    if payload.action_taken is not None:
        iv.action_taken = payload.action_taken

    iv.end_time = datetime.now(timezone.utc)
    iv.status = InterventionStatus.finished
    db.commit()
    db.refresh(iv)
    return to_out(iv)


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
    limit: int = 500,
) -> list[InterventionOut]:
    """History listing. Technicians only ever see their own entries."""
    query = (
        select(Intervention)
        .options(*_LOAD_RELATED)
        .join(Intervention.equipment)
        .join(Equipment.line)
        .order_by(Intervention.stop_time.desc())
        .limit(min(limit, 2000))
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
    return [to_out(iv) for iv in db.scalars(query)]


@router.patch("/{intervention_id}", response_model=InterventionOut)
def correct_intervention(
    intervention_id: int, payload: InterventionUpdate, user: CurrentUser, db: DbSession
) -> InterventionOut:
    """Correction of an entry. Every field change is written to the audit trail."""
    iv = db.scalar(select(Intervention).options(*_LOAD_RELATED).where(Intervention.id == intervention_id))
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

    record_changes(db, iv.id, user.id, changes)
    db.commit()
    db.refresh(iv)
    return to_out(iv)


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
