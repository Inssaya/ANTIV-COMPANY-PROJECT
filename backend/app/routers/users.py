# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Admin-only user management (technicians cannot touch other users).

Deletion policy — deliberately soft only:

A user is referenced by the interventions they opened, the work segments they
worked (including on other people's interventions), and the audit entries they
wrote. Hard-deleting such a row would either fail on the foreign keys or, worse,
require cascading through another technician's repair history. So an account
that has recorded work is **deactivated**, never removed: the history stays
intact and the account can be reactivated. Only an account with no interventions
at all is deleted outright, because there is nothing to lose.

Deactivation is gated by a code emailed to the ADMIN performing it — proof that
the person clicking really holds the admin's inbox, and a deliberate pause
before an action that removes somebody's access.
"""
import secrets
import string

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from .. import mailer
from ..codes import issue_code, verify_code
from ..deps import AdminUser, CurrentUser, DbSession
from ..models import (
    CodePurpose,
    Equipment,
    Intervention,
    InterventionSegment,
    InterventionStatus,
    Line,
    User,
    UserRole,
)
from ..ratelimit import REQUEST_CODE_PER_USER, limit_by_user
from ..schemas import (
    CodeSentOut,
    DeactivateWithCodeRequest,
    UserCreate,
    UserCreated,
    UserDetailOut,
    UserOut,
    UserUpdate,
)
from ..security import hash_password
from .interventions import to_out

router = APIRouter(prefix="/api/users", tags=["users"])

# Unambiguous alphabet: no O/0, l/1/I. These passwords get read off a screen and
# typed on a phone, and a misread character is indistinguishable from a wrong
# password.
_PASSWORD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"


def generate_password(length: int = 12) -> str:
    return "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(length))


@router.get("", response_model=list[UserOut])
def list_users(_: AdminUser, db: DbSession) -> list[User]:
    return list(db.scalars(select(User).order_by(User.full_name)))


@router.post("", response_model=UserCreated, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, _: AdminUser, db: DbSession) -> UserCreated:
    """Create an account. The password is generated unless one is supplied, and
    the credentials plus a verification code are emailed to the new user.

    The generated password is returned once, so the admin can hand it over
    directly when email is unconfigured or the send fails. It is never
    retrievable afterwards.
    """
    email = payload.email.strip()
    if db.scalar(select(User).where(func.lower(User.email) == email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")
    matricule = (payload.matricule or "").strip() or None
    if matricule and db.scalar(select(User).where(User.matricule == matricule)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this matricule already exists")

    generated = payload.password is None
    password = payload.password or generate_password()

    user = User(
        full_name=payload.full_name,
        matricule=matricule,
        email=email,
        phone=(payload.phone or "").strip() or None,
        password_hash=hash_password(password),
        role=payload.role,
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    sent = False
    if mailer.email_configured():
        code, minutes = issue_code(db, user_id=user.id, purpose=CodePurpose.email_verification)
        sent = mailer.send_new_account(user.email, user.full_name, password, code, minutes)

    out = UserCreated.model_validate(user, from_attributes=True)
    out.email_sent = sent
    # Only echo the password back when we generated it; one the admin typed is
    # already in their hands.
    out.generated_password = password if generated else None
    return out


@router.get("/{user_id}/detail", response_model=UserDetailOut)
def user_detail(user_id: int, _: AdminUser, db: DbSession) -> UserDetailOut:
    """Everything the admin's user popup shows.

    Administrators get the account panel with `has_analysis = False`: they
    record no repairs, so repair-time statistics would be an empty table
    pretending to be information.
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    out = UserDetailOut(user=UserOut.model_validate(user, from_attributes=True))
    if user.role == UserRole.admin:
        out.has_analysis = False
        return out

    # selectinload on segments: repair_time_seconds walks that lazy collection,
    # and reading it per row is the N+1 documented in the KPI router.
    finished = list(
        db.scalars(
            select(Intervention)
            .options(
                selectinload(Intervention.segments),
                joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
            )
            .where(
                Intervention.technician_id == user.id,
                Intervention.status == InterventionStatus.finished,
            )
        )
    )
    out.interventions_finished = len(finished)
    out.interventions_total = (
        db.scalar(select(func.count()).select_from(Intervention).where(Intervention.technician_id == user.id))
        or 0
    )
    out.interventions_in_progress = out.interventions_total - out.interventions_finished

    repairs = [iv.repair_time_seconds for iv in finished if iv.repair_time_seconds is not None]
    out.mttr_seconds = (sum(repairs) / len(repairs)) if repairs else None
    out.total_downtime_seconds = sum(iv.downtime_seconds or 0.0 for iv in finished)
    out.machines_worked = len({iv.equipment_id for iv in finished})
    out.last_intervention_at = max((iv.stop_time for iv in finished), default=None)

    recent = list(
        db.scalars(
            select(Intervention)
            .options(
                selectinload(Intervention.segments).joinedload(InterventionSegment.technician),
                selectinload(Intervention.parts),
                joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
                joinedload(Intervention.technician),
                joinedload(Intervention.active_technician),
            )
            .where(Intervention.technician_id == user.id)
            .order_by(Intervention.stop_time.desc())
            .limit(5)
        )
    )
    out.recent = [to_out(iv) for iv in recent]
    return out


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
    if payload.is_active is False and _intervention_count(db, user.id):
        # Deactivating somebody with recorded history goes through the
        # code-confirmed endpoint below, so it cannot happen on a stray click.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This user has recorded interventions — use the confirmed deactivation flow.",
        )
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


# --------------------------------------------------- confirmed deactivation

def _intervention_count(db, user_id: int) -> int:
    return (
        db.scalar(select(func.count()).select_from(Intervention).where(Intervention.technician_id == user_id))
        or 0
    )


@router.post(
    "/{user_id}/request-deactivation-code",
    response_model=CodeSentOut,
    # Sends mail on demand, so it is bombable like the other code endpoints.
    dependencies=[limit_by_user(REQUEST_CODE_PER_USER, "deactivate-request", "confirmation code requests")],
)
def request_deactivation_code(user_id: int, admin: AdminUser, db: DbSession) -> CodeSentOut:
    """Email the acting admin a code authorising this one deactivation.

    The code goes to the admin, not to the target: it proves the person clicking
    holds the admin's inbox, and it still works when the target has left and no
    longer reads their mail.
    """
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if target.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account")
    if not mailer.email_configured():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Email is not configured on this server, so no confirmation code can be sent.",
        )

    code, minutes = issue_code(
        db, user_id=admin.id, purpose=CodePurpose.user_deactivation, target_user_id=target.id
    )
    sent = mailer.send_deactivation_code(admin.email, admin.full_name, target.full_name, code, minutes)
    if not sent:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The mail server refused the message, so no code was delivered.",
        )
    return CodeSentOut(sent=True, expires_in_minutes=minutes, detail=f"Code sent to {admin.email}.")


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate_with_code(
    user_id: int, payload: DeactivateWithCodeRequest, admin: AdminUser, db: DbSession
) -> User:
    """Deactivate an account after checking the emailed code. History is kept."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if target.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account")
    if not verify_code(
        db,
        user_id=admin.id,
        purpose=CodePurpose.user_deactivation,
        code=payload.code,
        target_user_id=target.id,
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")

    target.is_active = False
    db.commit()
    db.refresh(target)
    return target


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin: AdminUser, db: DbSession) -> Response:
    """Remove an account that has no recorded work.

    An account WITH interventions is never deleted — the row is referenced by
    that history, by work segments on other people's interventions, and by
    audit entries. Deactivate it instead (see the module docstring).
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account")
    used = _intervention_count(db, user.id)
    if used:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This user has {used} intervention(s) — deactivate them instead of deleting to keep the history.",
        )
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
