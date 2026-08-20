# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Issue and verify the 8-digit codes sent by email.

Why 8 digits is enough: a code is single-use, expires in minutes, and is burned
after a few wrong guesses (``code_max_attempts``). Brute force needs unlimited
attempts; none of the three is available here. The stored value is a bcrypt
hash, so a database dump contains no usable codes.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import CodePurpose, VerificationCode
from .security import hash_password, verify_password


def generate_code() -> str:
    """A cryptographically random 8-digit code, leading zeros kept."""
    return f"{secrets.randbelow(100_000_000):08d}"


def _utc(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; Postgres returns aware ones."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def issue_code(
    db: Session,
    *,
    user_id: int,
    purpose: CodePurpose,
    target_user_id: int | None = None,
) -> tuple[str, int]:
    """Create a code for one purpose and return (plain_code, minutes_valid).

    Any earlier unused code for the same user and purpose is invalidated, so a
    second "resend" cannot leave two live codes behind.
    """
    settings = get_settings()
    minutes = settings.code_expire_minutes
    now = datetime.now(timezone.utc)

    for stale in db.scalars(
        select(VerificationCode).where(
            VerificationCode.user_id == user_id,
            VerificationCode.purpose == purpose,
            VerificationCode.used_at.is_(None),
        )
    ):
        stale.used_at = now

    plain = generate_code()
    db.add(
        VerificationCode(
            user_id=user_id,
            target_user_id=target_user_id,
            purpose=purpose,
            code_hash=hash_password(plain),
            expires_at=now + timedelta(minutes=minutes),
        )
    )
    db.commit()
    return plain, minutes


def verify_code(
    db: Session,
    *,
    user_id: int,
    purpose: CodePurpose,
    code: str,
    target_user_id: int | None = None,
) -> bool:
    """Check a code and consume it. True only for a live, matching code.

    A wrong guess counts against the attempt budget; exhausting it burns the
    code, so the caller must request a new one.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)

    record = db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.user_id == user_id,
            VerificationCode.purpose == purpose,
            VerificationCode.used_at.is_(None),
        )
        .order_by(VerificationCode.created_at.desc())
        .limit(1)
    )
    if record is None:
        return False
    if _utc(record.expires_at) < now:
        return False
    if target_user_id is not None and record.target_user_id != target_user_id:
        return False

    if not verify_password(code.strip(), record.code_hash):
        record.attempts += 1
        if record.attempts >= settings.code_max_attempts:
            record.used_at = now  # burned: too many wrong guesses
        db.commit()
        return False

    record.used_at = now
    db.commit()
    return True
