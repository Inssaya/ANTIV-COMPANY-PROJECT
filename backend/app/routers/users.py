"""Admin-only user management (technicians cannot touch other users)."""
from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import func, select

from ..deps import AdminUser, CurrentUser, DbSession
from ..models import Intervention, User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(_: AdminUser, db: DbSession) -> list[User]:
    return list(db.scalars(select(User).order_by(User.full_name)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, _: AdminUser, db: DbSession) -> User:
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")
    matricule = (payload.matricule or "").strip() or None
    if matricule and db.scalar(select(User).where(User.matricule == matricule)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this matricule already exists")
    user = User(
        full_name=payload.full_name,
        matricule=matricule,
        email=payload.email,
        phone=(payload.phone or "").strip() or None,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}/photo")
def get_user_photo(user_id: int, _: CurrentUser, db: DbSession) -> Response:
    user = db.get(User, user_id)
    if user is None or user.photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    return Response(content=user.photo, media_type=user.photo_mime or "image/jpeg")


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, payload: UserUpdate, admin: AdminUser, db: DbSession) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if payload.is_active is False and user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account")
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.matricule is not None:
        matricule = payload.matricule.strip() or None
        if matricule and db.scalar(select(User).where(User.matricule == matricule, User.id != user.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "A user with this matricule already exists")
        user.matricule = matricule
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin: AdminUser, db: DbSession) -> Response:
    """Hard-delete a user. Blocked for your own account and for users that have
    recorded interventions (deactivate those instead to preserve history)."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account")
    used = db.scalar(select(func.count()).select_from(Intervention).where(Intervention.technician_id == user.id))
    if used:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This user has {used} intervention(s) — deactivate them instead of deleting to keep the history.",
        )
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
