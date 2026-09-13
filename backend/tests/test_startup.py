# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Regression tests for the container boot sequence.

Each case here is a way the service used to die with "Exited with status 1"
before it ever served a request: a platform-issued database URL SQLAlchemy
refused, a Postgres a few seconds slower to come up than the app, and a
scheduler hour that overflowed past midnight.
"""
import subprocess
from pathlib import Path

import pytest
from apscheduler.schedulers.background import BackgroundScheduler

from app.config import Settings
from app.predictive import scheduler as scheduler_mod

ENTRYPOINT = Path(__file__).resolve().parent.parent / "docker-entrypoint.sh"


# --------------------------------------------------------- database URL
@pytest.mark.parametrize(
    "given, expected",
    [
        # What Render/Heroku/Fly hand out. SQLAlchemy 2 rejects it with
        # "Can't load plugin: sqlalchemy.dialects:postgres".
        (
            "postgres://user:pw@dbhost:5432/maintenance",
            "postgresql+psycopg2://user:pw@dbhost:5432/maintenance",
        ),
        # The other common spelling: a valid scheme, but it picks whichever
        # driver happens to be installed rather than the pinned psycopg2.
        (
            "postgresql://user:pw@dbhost:5432/maintenance",
            "postgresql+psycopg2://user:pw@dbhost:5432/maintenance",
        ),
        # Already explicit: left alone.
        (
            "postgresql+psycopg2://user:pw@dbhost:5432/maintenance",
            "postgresql+psycopg2://user:pw@dbhost:5432/maintenance",
        ),
    ],
)
def test_database_url_scheme_is_normalized(given, expected):
    assert Settings(database_url=given).database_url == expected


def test_database_url_keeps_credentials_and_query_parameters():
    """Only the scheme is rewritten — a percent-encoded password or an
    sslmode= the platform appended must survive untouched."""
    given = "postgres://user:p%23ss@dbhost:5432/maintenance?sslmode=require"
    assert Settings(database_url=given).database_url == (
        "postgresql+psycopg2://user:p%23ss@dbhost:5432/maintenance?sslmode=require"
    )


def test_non_postgres_url_is_left_alone():
    """The test suite itself runs on SQLite; the validator must not touch it."""
    assert Settings(database_url="sqlite://").database_url == "sqlite://"


# --------------------------------------------------------- scheduler hours
@pytest.mark.parametrize("run_hour, expected_weekly_hour", [(2, 3), (22, 23), (23, 0)])
def test_weekly_jobs_survive_a_late_nightly_hour(monkeypatch, run_hour, expected_weekly_hour):
    """PREDICTION_RUN_HOUR=23 used to build CronTrigger(hour=24), which raises
    ValueError — inside the lifespan handler, so the process never started."""
    monkeypatch.setattr(scheduler_mod, "_scheduler", None)
    monkeypatch.setattr(BackgroundScheduler, "start", lambda self, *a, **kw: None)
    monkeypatch.setattr(
        scheduler_mod,
        "get_settings",
        lambda: Settings(prediction_run_hour=run_hour, prediction_scheduler_enabled=True),
    )

    scheduler = scheduler_mod.start_scheduler()
    try:
        assert scheduler is not None
        for job_id in ("weekly_ml_self_check", "weekly_ai_report"):
            fields = {f.name: str(f) for f in scheduler.get_job(job_id).trigger.fields}
            assert fields["hour"] == str(expected_weekly_hour)
        nightly = {f.name: str(f) for f in scheduler.get_job("nightly_risk_scoring").trigger.fields}
        assert nightly["hour"] == str(run_hour)
    finally:
        scheduler_mod._scheduler = None


# --------------------------------------------------------- entrypoint script
def test_entrypoint_script_is_valid_shell():
    subprocess.run(["sh", "-n", str(ENTRYPOINT)], check=True)


def test_entrypoint_waits_and_retries_instead_of_exiting_on_the_first_failure():
    """The whole point of the script: a database that is not up *yet* must not
    take the container down. Guard the three properties that deliver that."""
    body = ENTRYPOINT.read_text()
    # Waits for the first successful connection rather than assuming one.
    assert "DB_WAIT_TIMEOUT" in body
    # Retries the migration instead of the old `alembic ... && ...` chain.
    assert "MIGRATE_RETRIES" in body
    assert "until alembic upgrade head; do" in body
    # Seeding is a convenience, never a reason to refuse to serve.
    assert "python -m app.seed ||" in body
    # uvicorn takes over PID 1 so the platform's SIGTERM is a clean shutdown.
    assert "exec uvicorn" in body
