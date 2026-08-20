# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Own profile: identity, personal stats, self-service edits, avatar."""
from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from ..deps import CurrentUser, DbSession
from ..models import Equipment, Intervention, InterventionStatus, Line
from ..schemas import ProfileStats, ProfileUpdate, UserOut
from ..security import hash_password
from .interventions import to_out

router = APIRouter(prefix="/api/profile", tags=["profile"])

MAX_PHOTO_SIZE = 2 * 1024 * 1024
ALLOWED_PHOTO_MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@router.get("/me", response_model=UserOut)
def get_me(user: CurrentUser) -> object:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(payload: ProfileUpdate, user: CurrentUser, db: DbSession) -> object:
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    db.commit()
    db.refresh(user)
    return user


@router.put("/me/photo", response_model=UserOut)
async def set_my_photo(user: CurrentUser, db: DbSession, file: UploadFile = File(...)) -> object:
    raw = await file.read()
    if len(raw) > MAX_PHOTO_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Photo must be under 2 MB")
    mime = file.content_type or ""
    if mime not in ALLOWED_PHOTO_MIMES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Photo must be JPEG, PNG, WebP or GIF")
    user.photo = raw
    user.photo_mime = mime
    db.commit()
    db.refresh(user)
    return user


@router.delete("/me/photo", response_model=UserOut)
def delete_my_photo(user: CurrentUser, db: DbSession) -> object:
    user.photo = None
    user.photo_mime = None
    db.commit()
    db.refresh(user)
    return user


@router.get("/me/photo")
def get_my_photo(user: CurrentUser) -> Response:
    if user.photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    return Response(content=user.photo, media_type=user.photo_mime or "image/jpeg")


@router.get("/stats", response_model=ProfileStats)
def my_stats(user: CurrentUser, db: DbSession) -> ProfileStats:
    finished = list(
        db.scalars(
            # selectinload: repair_time_seconds below walks the lazy `segments`
            # relationship — without this it is one SELECT per intervention.
            select(Intervention).options(selectinload(Intervention.segments)).where(
                Intervention.technician_id == user.id,
                Intervention.status == InterventionStatus.finished,
            )
        )
    )
    total = db.scalar(
        select(func.count()).select_from(Intervention).where(Intervention.technician_id == user.id)
    )

    repair_times = [iv.repair_time_seconds for iv in finished if iv.repair_time_seconds is not None]
    downtimes = [iv.downtime_seconds for iv in finished if iv.downtime_seconds is not None]

    recent = db.scalars(
        select(Intervention)
        .options(
            joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
            joinedload(Intervention.technician),
        )
        .where(Intervention.technician_id == user.id)
        .order_by(Intervention.stop_time.desc())
        .limit(5)
    )

    return ProfileStats(
        full_name=user.full_name,
        role=user.role,
        total_interventions=total or 0,
        mttr_seconds=sum(repair_times) / len(repair_times) if repair_times else None,
        total_downtime_seconds=sum(downtimes),
        recent=[to_out(iv) for iv in recent],
    )
