# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Level 1 risk engine — the DATA layer (loads interventions, scores machines).

Analogous to ``routers/kpi.py``: it pulls interventions from the DB, delegates
the pure math to ``reliability``/``features``, and returns ranked ``MachineRisk``
results with mandatory explainability factors (FR-07 / NFR-04 — no score is ever
produced without its contributing factors).

Champion selection:
  * If a promoted Level 2 model is passed in (``ml_model``), its calibrated
    probability is the score and its feature importances drive the factors.
  * Otherwise the Level 1 statistical score (conditional Weibull probability) is
    used. Level 1 is always a complete, shippable product on its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..models import Equipment, Intervention, InterventionKind, InterventionStatus, Line
from .features import FailureEvent, MachineFeatures, build_features

# Default risk-band thresholds on the [0,1] score (overridable via PredictionConfig).
DEFAULT_RED = 0.66
DEFAULT_ORANGE = 0.33
DEFAULT_HORIZON_DAYS = 7

RISK_RED = "red"
RISK_ORANGE = "orange"
RISK_GREEN = "green"


@dataclass
class Factor:
    """One explainability contributor shown next to a score."""

    factor: str  # human-readable label, e.g. "Days since last failure"
    value: str  # formatted value, e.g. "23 d (MTBF 15 d)"
    contribution: float  # 0..1 relative weight for ordering / a bar in the UI


@dataclass
class MachineRisk:
    equipment_id: int
    equipment_name: str
    line_name: str
    project_name: str
    score: float  # probability of failure within the horizon, [0,1]
    risk_level: str  # red | orange | green
    model_version: str
    horizon_days: int
    mtbf_days: float | None
    days_since_last_failure: float | None
    n_failures: int
    last_failure_type: str | None
    top_factors: list[Factor] = field(default_factory=list)


def risk_level(score: float, red: float = DEFAULT_RED, orange: float = DEFAULT_ORANGE) -> str:
    if score >= red:
        return RISK_RED
    if score >= orange:
        return RISK_ORANGE
    return RISK_GREEN


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def load_failures_by_machine(db: Session, equipment_ids: list[int] | None = None) -> dict[int, list[FailureEvent]]:
    """Load corrective (failure) interventions grouped per machine.

    Only kind == corrective counts as a failure: preventive (planned) work is
    excluded — it is not a breakdown. In-progress interventions are excluded too
    (no confirmed downtime yet).
    """
    query = (
        select(Intervention)
        # repair_time_seconds (below) walks the lazy `segments` relationship;
        # without this eager load it is one SELECT per intervention.
        .options(selectinload(Intervention.segments))
        .where(Intervention.status == InterventionStatus.finished)
        .where(Intervention.kind == InterventionKind.corrective)
    )
    if equipment_ids is not None:
        query = query.where(Intervention.equipment_id.in_(equipment_ids))

    by_machine: dict[int, list[FailureEvent]] = {}
    for iv in db.scalars(query):
        by_machine.setdefault(iv.equipment_id, []).append(
            FailureEvent(
                stop_time=_as_utc(iv.stop_time),
                repair_hours=(iv.repair_time_seconds or 0.0) / 3600.0,
                failure_type=iv.failure_type,
            )
        )
    return by_machine


def _park_median_mtbf(features_list: list[MachineFeatures]) -> float | None:
    vals = [f.mtbf_days for f in features_list if f.mtbf_days is not None]
    return float(np.median(vals)) if vals else None


def _l1_factors(feat: MachineFeatures, horizon_days: int) -> list[Factor]:
    """Derive the top explainability factors for a Level 1 score, most important
    first. Always returns at least one factor (never an empty list)."""
    factors: list[Factor] = []

    if feat.n_failures == 0:
        factors.append(Factor("History", "No recorded failures — baseline risk", 1.0))
        return factors

    # 1) Days since last failure relative to MTBF — the headline "overdue" signal.
    if feat.days_since_last_failure is not None and feat.mtbf_days:
        ratio = feat.days_since_last_failure / feat.mtbf_days if feat.mtbf_days else 0
        factors.append(
            Factor(
                "Days since last failure",
                f"{feat.days_since_last_failure:.0f} d vs MTBF {feat.mtbf_days:.0f} d",
                min(1.0, ratio),
            )
        )

    # 2) Recent failure frequency.
    if feat.failures_90d:
        factors.append(
            Factor("Recent failures (90 d)", f"{feat.failures_90d} in last 90 days", min(1.0, feat.failures_90d / 6.0))
        )

    # 3) Wear-out shape (Weibull k>1 means the hazard rises with age).
    if feat.weibull_shape is not None and feat.weibull_method == "weibull":
        wear = "wear-out" if feat.weibull_shape > 1.2 else "random"
        factors.append(
            Factor("Failure pattern", f"Weibull shape {feat.weibull_shape:.1f} ({wear})", min(1.0, feat.weibull_shape / 3.0))
        )

    # 4) Degradation trend.
    if feat.trend_ratio is not None and feat.trend_ratio > 1.0:
        factors.append(
            Factor("Failure-rate trend", f"{feat.trend_ratio:.1f}× vs prior period (rising)", min(1.0, (feat.trend_ratio - 1.0)))
        )

    if not factors:  # safety net — never return a score without a factor
        factors.append(Factor("Baseline", f"P(fail ≤ {horizon_days} d) from reliability model", feat.l1_score))
    return sorted(factors, key=lambda f: f.contribution, reverse=True)[:4]


def score_machines(
    db: Session,
    as_of: datetime | None = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    red: float = DEFAULT_RED,
    orange: float = DEFAULT_ORANGE,
    ml_model=None,  # optional trained Level 2 model (app.predictive.ml.MLModel)
) -> list[MachineRisk]:
    """Score every ACTIVE machine and return the ranked list (highest risk first).

    This is what the nightly job and the manual recompute both call.
    """
    as_of = _as_utc(as_of) if as_of else datetime.now(timezone.utc)

    machines = list(
        db.scalars(
            select(Equipment)
            .options(joinedload(Equipment.line).joinedload(Line.project))
            .where(Equipment.is_active.is_(True))
        )
    )
    failures_by_machine = load_failures_by_machine(db, [m.id for m in machines])

    # First pass: features (need park-median MTBF for cold-start fallback).
    prelim = {
        m.id: build_features(failures_by_machine.get(m.id, []), as_of=as_of, horizon_days=horizon_days)
        for m in machines
    }
    park_median = _park_median_mtbf(list(prelim.values()))

    model_version = ml_model.version if ml_model is not None else "L1-weibull"

    results: list[MachineRisk] = []
    for m in machines:
        feat = build_features(
            failures_by_machine.get(m.id, []),
            as_of=as_of,
            horizon_days=horizon_days,
            park_median_mtbf=park_median,
        )
        if ml_model is not None:
            score = ml_model.predict_proba_one(feat)
            factors = ml_model.factors(feat)
        else:
            score = feat.l1_score
            factors = _l1_factors(feat, horizon_days)

        results.append(
            MachineRisk(
                equipment_id=m.id,
                equipment_name=m.name,
                line_name=m.line.name,
                project_name=m.line.project.name,
                score=round(float(score), 4),
                risk_level=risk_level(score, red, orange),
                model_version=model_version,
                horizon_days=horizon_days,
                mtbf_days=round(feat.mtbf_days, 1) if feat.mtbf_days is not None else None,
                days_since_last_failure=(
                    round(feat.days_since_last_failure, 1) if feat.days_since_last_failure is not None else None
                ),
                n_failures=feat.n_failures,
                last_failure_type=feat.last_failure_type,
                top_factors=factors,
            )
        )

    results.sort(key=lambda r: r.score, reverse=True)
    return results
