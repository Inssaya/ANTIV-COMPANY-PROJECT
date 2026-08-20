# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Admin management of failure-type categories (the technician dropdown).

- Rename cascades to existing interventions so KPI grouping stays consistent.
- A type already used by an intervention can never be hard-deleted: DELETE
  deactivates it instead (it disappears from the dropdown, history keeps it).
"""
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, update

from ..deps import AdminUser, CurrentUser, DbSession
from ..models import FailureType, Intervention
from ..schemas import FailureTypeCreate, FailureTypeOut, FailureTypeUpdate

router = APIRouter(prefix="/api/failure-types", tags=["failure-types"])


def _usage_count(db, name: str) -> int:
    return db.scalar(select(func.count()).select_from(Intervention).where(Intervention.failure_type == name)) or 0


@router.get("", response_model=list[FailureTypeOut])
def list_failure_types(_: CurrentUser, db: DbSession, include_inactive: bool = False) -> list[FailureType]:
    query = select(FailureType).order_by(FailureType.name)
    if not include_inactive:
        query = query.where(FailureType.is_active.is_(True))
    return list(db.scalars(query))


@router.post("", response_model=FailureTypeOut, status_code=status.HTTP_201_CREATED)
def create_failure_type(payload: FailureTypeCreate, _: AdminUser, db: DbSession) -> FailureType:
    if db.scalar(select(FailureType).where(FailureType.name == payload.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This failure type already exists")
    failure_type = FailureType(name=payload.name)
    db.add(failure_type)
    db.commit()
    db.refresh(failure_type)
    return failure_type


@router.patch("/{type_id}", response_model=FailureTypeOut)
def update_failure_type(type_id: int, payload: FailureTypeUpdate, _: AdminUser, db: DbSession) -> FailureType:
    failure_type = db.get(FailureType, type_id)
    if failure_type is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Failure type not found")

    if payload.name is not None and payload.name != failure_type.name:
        if db.scalar(select(FailureType).where(FailureType.name == payload.name, FailureType.id != type_id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "This failure type already exists")
        # Cascade the rename so existing interventions keep grouping correctly.
        db.execute(
            update(Intervention)
            .where(Intervention.failure_type == failure_type.name)
            .values(failure_type=payload.name)
        )
        failure_type.name = payload.name

    if payload.is_active is not None:
        failure_type.is_active = payload.is_active

    db.commit()
    db.refresh(failure_type)
    return failure_type


@router.delete("/{type_id}", response_model=FailureTypeOut | None)
def delete_failure_type(type_id: int, _: AdminUser, db: DbSession) -> FailureType | None:
    """Hard-delete only if never used by an intervention; otherwise deactivate."""
    failure_type = db.get(FailureType, type_id)
    if failure_type is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Failure type not found")
    if _usage_count(db, failure_type.name):
        failure_type.is_active = False
        db.commit()
        db.refresh(failure_type)
        return failure_type  # deactivated, kept for history
    db.delete(failure_type)
    db.commit()
    return None
