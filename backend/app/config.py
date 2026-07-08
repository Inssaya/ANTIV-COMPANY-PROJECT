"""Application settings, loaded from environment variables (see .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://maintenance:maintenance@db:5432/maintenance"
    jwt_secret: str = "dev-secret-do-not-use-in-production"
    jwt_expire: int = 720  # minutes; long-lived so technicians stay logged in a full shift
    admin_email: str = "admin@local"
    admin_password: str = "admin"
    admin_full_name: str = "Administrator"
    local_timezone: str = "UTC"
    kpi_refresh_minutes: int = 15

    model_config = {"env_file": ".env", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
