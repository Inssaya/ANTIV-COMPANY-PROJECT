# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Orchestration for the predictive module: run the scoring pipeline and persist
results. Shared by the nightly scheduler job and the manual recompute endpoint.

This is the thin "glue" layer — it owns transactions and config resolution; the
statistical/ML work lives in reliability/features/engine/ml.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ModelVersion, Prediction, PredictionConfig
from .engine import DEFAULT_HORIZON_DAYS, DEFAULT_ORANGE, DEFAULT_RED, MachineRisk, score_machines
from .ml import MLModel

logger = logging.getLogger("uvicorn.error")


def get_or_create_config(db: Session) -> PredictionConfig:
    """Return the single config row, creating it with defaults if missing
    (defensive — the migration seeds it, but tests build the schema directly)."""
    cfg = db.scalar(select(PredictionConfig).limit(1))
    if cfg is None:
        cfg = PredictionConfig(red_threshold=DEFAULT_RED, orange_threshold=DEFAULT_ORANGE, horizon_days=DEFAULT_HORIZON_DAYS)
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def ensure_l1_model_version(db: Session) -> ModelVersion:
    """Make sure the always-present Level 1 model has a registry row (FR-06)."""
    mv = db.scalar(select(ModelVersion).where(ModelVersion.name == "L1-weibull"))
    if mv is None:
        mv = ModelVersion(
            name="L1-weibull",
            level=1,
            algorithm="weibull",
            is_champion=True,
            notes="Level 1 statistical engine (MTBF/Weibull conditional probability).",
        )
        db.add(mv)
        db.commit()
        db.refresh(mv)
    return mv


def load_champion_model(db: Session, cfg: PredictionConfig) -> MLModel | None:
    """Load the promoted Level 2 model if one is champion, else None (=> use L1).

    Fails safe: if the artifact is missing/corrupt, log and fall back to L1 so the
    nightly job never dies (mirrors the KPI refresh loop's resilience).
    """
    if cfg.champion_model_version_id is None:
        return None
    mv = db.get(ModelVersion, cfg.champion_model_version_id)
    if mv is None or mv.level != 2 or not mv.artifact_path:
        return None
    try:
        return MLModel.load(mv.artifact_path)
    except Exception:
        logger.exception("Failed to load champion model %s; falling back to Level 1", mv.name)
        return None


def run_scoring(db: Session, as_of: datetime | None = None) -> tuple[datetime, str, list[MachineRisk]]:
    """Score every active machine with the current champion and persist a fresh
    batch of prediction rows. Returns (run_date, model_version, results)."""
    cfg = get_or_create_config(db)
    ensure_l1_model_version(db)
    ml_model = load_champion_model(db, cfg)

    run_date = as_of or datetime.now(timezone.utc)
    results = score_machines(
        db,
        as_of=run_date,
        horizon_days=int(cfg.horizon_days),
        red=float(cfg.red_threshold),
        orange=float(cfg.orange_threshold),
        ml_model=ml_model,
    )

    model_version = ml_model.version if ml_model is not None else "L1-weibull"
    for r in results:
        db.add(
            Prediction(
                equipment_id=r.equipment_id,
                run_date=run_date,
                score=r.score,
                risk_level=r.risk_level,
                horizon_days=r.horizon_days,
                model_version=model_version,
                mtbf_days=r.mtbf_days,
                days_since_last_failure=r.days_since_last_failure,
                n_failures=r.n_failures,
                last_failure_type=r.last_failure_type,
                top_factors=json.dumps([asdict(f) for f in r.top_factors]),
            )
        )
    db.commit()
    logger.info("Predictive scoring run %s: %d machines scored (%s)", run_date.isoformat(), len(results), model_version)
    return run_date, model_version, results
