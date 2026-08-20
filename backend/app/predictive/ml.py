# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Level 2 machine-learning classifier (Phase 6).

Predicts "will this machine fail within the next `horizon` days?" (binary) from
the same feature vector the Level 1 engine and the backtester use — so the three
levels never disagree on inputs.

Pipeline:
  * Build a WEEKLY sliding-window training set: one row per machine per week, its
    features as-of that week (no future leakage) and the label (failed in the next
    horizon days). 24 months of synthetic data yields several thousand rows.
  * Train a Logistic Regression baseline, then a RandomForest, both with
    ``class_weight='balanced'`` because failures are rare (class imbalance).
  * Pick whichever validates better, calibrate is implicit via predict_proba.
  * Serialize with joblib; expose ``predict_proba_one`` / ``factors`` for the
    engine, so a promoted model plugs straight in as the champion.

CPU-only, no GPU (NFR-08). Everything runs on-premise.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import joblib
import numpy as np
from sqlalchemy.orm import Session

from ..config import get_settings
from .engine import Factor, load_failures_by_machine
from .features import FEATURE_NAMES, FailureEvent, MachineFeatures, build_features

logger = logging.getLogger("uvicorn.error")


@dataclass
class TrainingResult:
    version: str
    algorithm: str
    n_rows: int
    n_positive: int
    cv_roc_auc: float
    artifact_path: str
    feature_importances: dict[str, float]
    # Set when training succeeded but the .joblib file could not be written
    # (disk full, MODELS_DIR unwritable). The trained model still exists
    # in-memory and can be used immediately, but the admin needs to know it
    # will not survive a restart — that is precisely the gap that let a
    # registry row silently outlive its artifact (see routers/predictions.py
    # `_config_out`'s champion_available check).
    save_error: str | None = None


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _failed_within(failures: list[FailureEvent], start: datetime, horizon_days: int) -> bool:
    end = start + timedelta(days=horizon_days)
    return any(start <= _as_utc(f.stop_time) < end for f in failures)


def build_training_frame(
    failures_by_machine: dict[int, list[FailureEvent]],
    horizon_days: int,
    step_days: int = 7,
) -> tuple[np.ndarray, np.ndarray]:
    """Weekly sliding-window (X, y). One row per machine per week."""
    all_times = [_as_utc(f.stop_time) for evs in failures_by_machine.values() for f in evs]
    if not all_times:
        return np.empty((0, len(FEATURE_NAMES))), np.empty((0,))
    lo, hi = min(all_times), max(all_times)
    start = lo + timedelta(days=step_days)
    last = hi - timedelta(days=horizon_days)

    rows: list[list[float]] = []
    labels: list[int] = []
    as_of = start
    while as_of <= last:
        # Park-median MTBF at this week for cold-start fallback.
        prelim = [
            build_features(evs, as_of=as_of, horizon_days=horizon_days)
            for evs in failures_by_machine.values()
        ]
        mtbfs = [f.mtbf_days for f in prelim if f.mtbf_days is not None]
        park_median = float(np.median(mtbfs)) if mtbfs else None
        for evs in failures_by_machine.values():
            feat = build_features(evs, as_of=as_of, horizon_days=horizon_days, park_median_mtbf=park_median)
            rows.append(feat.vector())
            labels.append(1 if _failed_within(evs, as_of, horizon_days) else 0)
        as_of = as_of + timedelta(days=step_days)

    return np.asarray(rows, dtype=float), np.asarray(labels, dtype=int)


class MLModel:
    """A trained Level 2 model + the metadata the engine needs to score & explain."""

    def __init__(self, estimator, algorithm: str, version: str, importances: dict[str, float]):
        self.estimator = estimator
        self.algorithm = algorithm
        self.version = version
        self.importances = importances

    def predict_proba_one(self, feat: MachineFeatures) -> float:
        x = np.asarray([feat.vector()], dtype=float)
        proba = float(self.estimator.predict_proba(x)[0][1])
        return min(1.0, max(0.0, proba))

    def factors(self, feat: MachineFeatures) -> list[Factor]:
        """Explainability for an ML score: the globally most important features,
        annotated with this machine's current value (FR-07)."""
        vec = dict(zip(FEATURE_NAMES, feat.vector()))
        ranked = sorted(self.importances.items(), key=lambda kv: kv[1], reverse=True)
        out: list[Factor] = []
        for name, imp in ranked[:4]:
            if imp <= 0:
                continue
            val = vec.get(name, -1.0)
            shown = "n/a" if val == -1.0 else f"{val:.1f}"
            out.append(Factor(_pretty(name), f"{shown} (importance {imp:.0%})", float(imp)))
        if not out:  # never return a score without a factor
            out.append(Factor("Model", f"{self.algorithm} probability", 1.0))
        return out

    def save(self, path: str) -> None:
        """Raises on failure — every OTHER disk write in this module
        (retrieval.py's index cache, data.py's backups) treats persistence as
        best-effort and degrades gracefully; the caller here (`train()`) is
        what applies that same policy, because it also has to decide what the
        training RESULT means when the file could not be written."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        joblib.dump(
            {"estimator": self.estimator, "algorithm": self.algorithm,
             "version": self.version, "importances": self.importances},
            path,
        )

    @staticmethod
    def load(path: str) -> "MLModel":
        blob = joblib.load(path)
        return MLModel(blob["estimator"], blob["algorithm"], blob["version"], blob["importances"])


_PRETTY = {
    "mtbf_days": "MTBF",
    "days_since_last_failure": "Days since last failure",
    "failures_30d": "Failures (30 d)",
    "failures_90d": "Failures (90 d)",
    "failures_180d": "Failures (180 d)",
    "weibull_shape": "Weibull shape",
    "hazard_ratio": "Hazard ratio",
    "trend_ratio": "Failure-rate trend",
    "l1_score": "Level 1 score",
}


def _pretty(name: str) -> str:
    return _PRETTY.get(name, name)


def train(
    db: Session,
    horizon_days: int = 7,
    seed: int = 42,
) -> tuple[MLModel | None, TrainingResult | None]:
    """Train the Level 2 model. Returns (model, result) or (None, None) if there
    is not enough data / not enough positive examples to learn from."""
    # Imported lazily so the rest of the module (and tests) don't require sklearn
    # unless training is actually invoked.
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    failures_by_machine = load_failures_by_machine(db)
    X, y = build_training_frame(failures_by_machine, horizon_days=horizon_days)
    n_pos = int(y.sum()) if len(y) else 0
    if len(y) < 50 or n_pos < 10:
        return None, None  # too little signal — Level 1 stays champion

    version = f"L2-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"

    candidates = {
        "logistic_regression": make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000)
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=200, class_weight="balanced", random_state=seed, n_jobs=-1
        ),
    }

    best_name, best_est, best_auc = None, None, -1.0
    for name, est in candidates.items():
        try:
            scores = cross_val_score(est, X, y, cv=4, scoring="roc_auc")
            auc = float(np.mean(scores))
        except Exception:
            continue
        if auc > best_auc:
            best_name, best_est, best_auc = name, est, auc

    if best_est is None:
        return None, None

    best_est.fit(X, y)
    importances = _extract_importances(best_est, best_name)

    settings = get_settings()
    artifact_path = os.path.join(settings.models_dir, f"{version}.joblib")
    model = MLModel(best_est, best_name, version, importances)

    save_error = None
    try:
        model.save(artifact_path)
    except OSError as exc:
        # Training itself succeeded — do not throw the result away over a
        # storage problem. The model is usable immediately (e.g. for the
        # champion/challenger backtest that runs right after this returns);
        # it just cannot be reloaded after a restart, which the caller must
        # be told rather than discover later as a missing champion file.
        logger.warning("Could not save trained model to %s: %s", artifact_path, exc)
        save_error = str(exc)

    result = TrainingResult(
        version=version,
        algorithm=best_name,
        n_rows=len(y),
        n_positive=n_pos,
        cv_roc_auc=round(best_auc, 4),
        artifact_path=artifact_path,
        feature_importances={k: round(v, 4) for k, v in importances.items()},
        save_error=save_error,
    )
    return model, result


def _extract_importances(estimator, algorithm: str) -> dict[str, float]:
    """Normalized (sum-to-1) per-feature importance for the explainability display."""
    if algorithm == "random_forest":
        raw = np.abs(estimator.feature_importances_)
    else:
        # LogisticRegression sits behind a StandardScaler in a pipeline.
        clf = estimator.steps[-1][1] if hasattr(estimator, "steps") else estimator
        raw = np.abs(clf.coef_[0])
    total = float(raw.sum()) or 1.0
    return {name: float(w / total) for name, w in zip(FEATURE_NAMES, raw)}
