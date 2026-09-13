# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Nightly risk-scoring job (Phase 5), driven by APScheduler.

Runs at a fixed off-peak hour (default 02:00 in the plant's local timezone) and
re-scores every active machine, persisting a fresh predictions batch. On-premise
only — no external calls. Wrapped so a failure logs but never crashes the app,
mirroring the KPI refresh loop's fail-safe design.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from ..config import get_settings
from ..database import SessionLocal
from .service import run_scoring

logger = logging.getLogger("uvicorn.error")

_scheduler: BackgroundScheduler | None = None


def _nightly_job() -> None:
    """The scheduled task: one scoring run in its own DB session, then the
    RAG retrieval index rebuild (heavy vectorization done off-peak and saved
    to the models volume; the assistant serves it from memory at query time)."""
    db = SessionLocal()
    try:
        run_scoring(db)
    except Exception:  # keep the scheduler alive; the next run will retry
        logger.exception("Nightly predictive scoring job failed")
    finally:
        db.close()

    from ..ai.retrieval import build_and_save

    db = SessionLocal()
    try:
        index = build_and_save(db)
        if index is not None:
            logger.info("RAG index rebuilt: %d cases vectorized", len(index.ids))
    except Exception:
        logger.exception("Nightly RAG index rebuild failed")
    finally:
        db.close()


def _weekly_report_job() -> None:
    """Monday: generate the AI weekly report for the week that just ended.
    Data and charts always generate; the narrative needs the API key."""
    from ..ai.report import generate_report

    db = SessionLocal()
    try:
        report = generate_report(db)
        logger.info("Weekly AI report generated: W%d %d (status %s)", report.cw, report.year, report.status)
    except Exception:
        logger.exception("Weekly AI report generation failed")
    finally:
        db.close()


def _weekly_ml_job() -> None:
    """Weekly self-check (replaces the manual 'engineering tools' buttons):
    run the backtest for the lift evidence, then train/challenge Level 2 —
    the champion only changes if the challenger measurably beats it. The
    outcome is written to the data-operations trace so the Predictions page
    (and the Files page) can show when it last ran and what it found."""
    # Imported lazily to avoid a circular import (routers import predictive.*).
    from ..routers.data import record_operation
    from ..routers.predictions import run_backtest, train_model

    db = SessionLocal()
    try:
        # The router functions only use their `db` argument; auth is a FastAPI
        # dependency and does not apply to direct calls from the scheduler.
        report = run_backtest(None, db, top_k=10)
        train = train_model(None, db)
        summary = (
            f"backtest lift {report.lift}× (target ≥2×: {'met' if report.meets_target else 'NOT met'})"
            + (f" · {train.message}" if train.message else "")
        )
        record_operation(db, action="ml", category="self-check", filename="-", summary=summary[:900], user_id=None)
        logger.info("Weekly ML self-check done: %s", summary)
    except Exception:
        logger.exception("Weekly ML self-check failed")
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler | None:
    """Start the background scheduler if enabled. Idempotent."""
    global _scheduler
    settings = get_settings()
    if not settings.prediction_scheduler_enabled:
        logger.info("Predictive scheduler disabled by configuration")
        return None
    if _scheduler is not None:
        return _scheduler

    scheduler = BackgroundScheduler(timezone=settings.local_timezone)
    # The two weekly jobs run an hour after the nightly slot. Wrap at midnight:
    # PREDICTION_RUN_HOUR=23 gives hour=24, which CronTrigger rejects outright —
    # the exception escaped the lifespan handler and the process died on boot.
    hour_after = (settings.prediction_run_hour + 1) % 24
    scheduler.add_job(
        _nightly_job,
        CronTrigger(hour=settings.prediction_run_hour, minute=0),
        id="nightly_risk_scoring",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Weekly self-check: Sunday, one hour after the nightly scoring slot.
    scheduler.add_job(
        _weekly_ml_job,
        CronTrigger(day_of_week="sun", hour=hour_after, minute=0),
        id="weekly_ml_self_check",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    # Weekly AI report: Monday morning, covering the week that just ended.
    if settings.ai_report_enabled:
        scheduler.add_job(
            _weekly_report_job,
            CronTrigger(day_of_week="mon", hour=hour_after, minute=30),
            id="weekly_ai_report",
            replace_existing=True,
            misfire_grace_time=3600,
        )
    scheduler.start()
    _scheduler = scheduler
    logger.info(
        "Predictive scheduler started: nightly risk scoring at %02d:00 %s",
        settings.prediction_run_hour,
        settings.local_timezone,
    )
    return scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
