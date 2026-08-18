"""Login, identity, and self-service password recovery.

Recovery exists because only an admin can create accounts and reset passwords:
without it, ten forgotten passwords in a morning is ten interruptions for one
person. The flow is entirely self-service — request a code by email, then use
it once to set a new password.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from .. import mailer
from ..codes import issue_code, verify_code
from ..config import get_settings
from ..deps import CurrentUser, DbSession
from ..models import CodePurpose, User
from ..schemas import (
    CodeSentOut,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
    VerifyEmailRequest,
)
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _by_email(db, email: str) -> User | None:
    """Case-insensitive lookup.

    Addresses are stored as typed but matched case-insensitively: somebody
    typing `Yassine@...` must reach the same account as `yassine@...`, or
    password recovery silently fails for them.
    """
    return db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))


def _mask_email(email: str) -> str:
    """`yassine@gmail.com` -> `y*****e@gmail.com`.

    Confirms which address received the code without reprinting it in full, so
    a screen glanced at over somebody's shoulder gives nothing away.
    """
    name, _, domain = email.partition("@")
    if not domain:
        return email
    if len(name) <= 2:
        return f"{name[0]}*@{domain}"
    return f"{name[0]}{'*' * (len(name) - 2)}{name[-1]}@{domain}"


def _reset_body(full_name: str, code: str, minutes: int) -> str:
    return (
        f"Hello {full_name},\n\n"
        f"Your password reset code is:\n\n    {code}\n\n"
        f"It expires in {minutes} minutes and can be used once.\n\n"
        "If you did not request this, you can ignore this message — your\n"
        "password has not changed.\n"
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    # Case-insensitive, matching password recovery — otherwise an address that
    # can be reset cannot be logged into, which is a confusing pair of rules.
    user = _by_email(db, payload.email)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is deactivated")
    # An unverified address is NOT a login gate: the admin set this password, so
    # the account is usable immediately. Verification only tells us whether we
    # can reach the address for a future password reset.
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id, user.role.value))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return user


# ------------------------------------------------------- password recovery

@router.post("/forgot-password", response_model=CodeSentOut)
def forgot_password(payload: ForgotPasswordRequest, db: DbSession) -> CodeSentOut:
    """Email a single-use reset code.

    Unknown addresses are rejected outright rather than answered with a vague
    "if that address exists...". That is a deliberate trade: the vague answer
    hides whether an address has an account, but on a tool where accounts are
    created by one admin for a known team, that protection buys little and costs
    a lot — somebody who mistypes their address waits for a code that was never
    going to arrive, and calls the admin anyway, which is the interruption this
    feature exists to remove.

    A code is only ever sent to the address stored on the account, so a typo
    cannot deliver somebody else's reset code to the person who typed it.
    """
    user = _by_email(db, payload.email)
    if user is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No account uses this email address. Check the spelling, or ask an administrator.",
        )
    if not user.is_active:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "This account is deactivated. Ask an administrator to reactivate it.",
        )
    if not mailer.email_configured():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Email is not configured on this server, so no code can be sent. "
            "Ask an administrator to reset your password.",
        )

    code, minutes = issue_code(db, user_id=user.id, purpose=CodePurpose.password_reset)
    sent, detail = mailer.send_email_detailed(
        user.email,
        "Your password reset code",
        _reset_body(user.full_name, code, minutes),
    )
    if not sent:
        # The caller is waiting for an email that is not coming. Telling them it
        # was sent would leave them retrying forever.
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"The code could not be delivered. {detail}",
        )
    return CodeSentOut(
        sent=True,
        expires_in_minutes=minutes,
        detail=f"A code was sent to {_mask_email(user.email)}.",
    )


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(payload: ResetPasswordRequest, db: DbSession) -> None:
    """Consume a reset code and set the new password.

    A wrong code and an unknown address give the same error, for the same
    enumeration reason as above.
    """
    user = _by_email(db, payload.email)
    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")

    if user is None or not user.is_active:
        raise invalid
    if not verify_code(db, user_id=user.id, purpose=CodePurpose.password_reset, code=payload.code):
        raise invalid

    user.password_hash = hash_password(payload.new_password)
    # Receiving mail at that address is itself proof we can reach it.
    user.is_verified = True
    db.commit()


# ---------------------------------------------------------- email verification

@router.post("/request-verification", response_model=CodeSentOut)
def request_verification(user: CurrentUser, db: DbSession) -> CodeSentOut:
    """Send a verification code to one's own address."""
    settings = get_settings()
    if user.is_verified:
        return CodeSentOut(
            sent=False,
            expires_in_minutes=settings.code_expire_minutes,
            detail="This address is already verified.",
        )
    if not mailer.email_configured():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Email is not configured on this server, so no code can be sent.",
        )
    code, minutes = issue_code(db, user_id=user.id, purpose=CodePurpose.email_verification)
    sent = mailer.send_email_verification(user.email, user.full_name, code, minutes)
    return CodeSentOut(
        sent=sent,
        expires_in_minutes=minutes,
        detail="Code sent." if sent else "The mail server refused the message — check the SMTP settings.",
    )


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
def verify_email(payload: VerifyEmailRequest, user: CurrentUser, db: DbSession) -> None:
    if not verify_code(db, user_id=user.id, purpose=CodePurpose.email_verification, code=payload.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")
    user.is_verified = True
    db.commit()

