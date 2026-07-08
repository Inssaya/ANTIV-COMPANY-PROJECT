"""Idempotent startup seed: creates the initial admin user if no admin exists.

Run automatically by the container entrypoint after migrations:
    python -m app.seed
Credentials come from ADMIN_EMAIL / ADMIN_PASSWORD / ADMIN_FULL_NAME env vars.
"""
from sqlalchemy import select

from .config import get_settings
from .database import SessionLocal
from .models import User, UserRole
from .security import hash_password


def seed() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        existing_admin = db.scalar(select(User).where(User.role == UserRole.admin).limit(1))
        if existing_admin is not None:
            print("Seed: admin user already exists, nothing to do.")
            return
        db.add(
            User(
                full_name=settings.admin_full_name,
                email=settings.admin_email,
                password_hash=hash_password(settings.admin_password),
                role=UserRole.admin,
                is_active=True,
            )
        )
        db.commit()
        print(f"Seed: created initial admin user {settings.admin_email!r}.")


if __name__ == "__main__":
    seed()
