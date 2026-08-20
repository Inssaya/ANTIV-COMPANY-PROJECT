# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Password hashing (bcrypt via passlib) and JWT creation/validation."""
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext

from .config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: int, role: str) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire)
    payload = {"sub": str(user_id), "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Returns the JWT payload; raises jwt.InvalidTokenError (incl. expiry) on failure."""
    return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM])
