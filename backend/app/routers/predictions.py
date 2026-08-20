# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Predictive Maintenance endpoints (admin-only, reuse the platform auth).

Read path (fast, < 500 ms — NFR-03): the ranked list and machine detail read the
LATEST persisted predictions, never recomputing on request. Write path: recompute,
backtest, train and synthetic-generation are explicit admin actions.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from ..deps import AdminUser, DbSession
from ..models import (
    Equipment,
    Intervention,
    InterventionStatus,
    Line,
    ModelVersion,
    Prediction,
    PredictionConfig,
)
from ..predictive import backtest as bt
from ..predictive import ml as ml_mod
from ..predictive.engine import (
    DEFAULT_HORIZON_DAYS,
    _l1_factors,
    load_failures_by_machine,
    score_machines,
)
from ..predictive.features import build_features
from ..predictive.generator import generate, has_any_data
from ..predictive.service import (
    ensure_l1_model_version,
    get_or_create_config,
    load_champion_model,
    run_scoring,
)
from ..schemas import (
    BacktestFoldOut,
    BacktestReportOut,
    FailureHistoryRow,
    GenerateSyntheticIn,
    GenerateSyntheticOut,
    MachineRiskDetailOut,
    ModelVersionOut,
    PredictionConfigIn,
    PredictionConfigOut,
    PredictionListOut,
    PredictionOut,
    RecomputeResult,
    RiskFactor,
    ScoreHistoryRow,
    TrainResultOut,
)

router = APIRouter(prefix="/api/predictions", tags=["predictions"])


def _factors_from_json(raw: str) -> list[RiskFactor]:
    try:
        return [RiskFactor(**f) for f in json.loads(raw or "[]")]
    except Exception:
        return []


def _config_out(db, cfg: PredictionConfig) -> PredictionConfigOut:
    """Report the champion honestly, including when it can no longer score.

    The registry (this DB row + `model_versions`) survives a redeploy; the
    .joblib artifact under `models_dir` does not on a host with ephemeral
    storage. Without this check the config screen would go on claiming
    "machine-learning model" while every actual score has already fallen back
    to Level 1 (`load_champion_model` does that fallback safely, but silently
    — this is what surfaces it instead of leaving it to be discovered only in
    the per-prediction `model_version`, up to a week later at the next
    self-check).
    """
    out = PredictionConfigOut.model_validate(cfg)
    if cfg.champion_model_version_id is not None:
        mv = db.get(ModelVersion, cfg.champion_model_version_id)
        out.champion_name = mv.name if mv else None
        out.champion_available = bool(mv and mv.artifact_path and os.path.isfile(mv.artifact_path))
    return out


# ---------- Read path: ranked list ----------
@router.get("", response_model=PredictionListOut)
def list_predictions(_: AdminUser, db: DbSession) -> PredictionListOut:
    """Ranked risk list from the most recent scoring run (highest risk first).

    Reads persisted rows only, so it stays well under the 500 ms latency budget.
    """
    cfg = get_or_create_config(db)
    latest_run = db.scalar(select(Prediction.run_date).order_by(Prediction.run_date.desc()).limit(1))
    if latest_run is None:
        return PredictionListOut(
            run_date=None, model_version=None, horizon_days=int(cfg.horizon_days),
            red=0, orange=0, green=0, total=0, predictions=[],
        )

    rows = list(
        db.scalars(
            select(Prediction)
            .options(joinedload(Prediction.equipment).joinedload(Equipment.line).joinedload(Line.project))
            .where(Prediction.run_date == latest_run)
            .order_by(Prediction.score.desc())
        )
    )

    # Pure read: every displayed figure was snapshotted at scoring time, so no
    # per-request feature rebuild happens here (keeps the list under 500 ms).
    preds: list[PredictionOut] = []
    counts = {"red": 0, "orange": 0, "green": 0}
    for r in rows:
        counts[r.risk_level] = counts.get(r.risk_level, 0) + 1
        preds.append(
            PredictionOut(
                equipment_id=r.equipment_id,
                equipment_name=r.equipment.name,
                line_name=r.equipment.line.name,
                project_name=r.equipment.line.project.name,
                score=float(r.score),
                risk_level=r.risk_level,
                horizon_days=int(r.horizon_days),
                model_version=r.model_version,
                run_date=r.run_date,
                mtbf_days=float(r.mtbf_days) if r.mtbf_days is not None else None,
                days_since_last_failure=(
                    float(r.days_since_last_failure) if r.days_since_last_failure is not None else None
                ),
                n_failures=r.n_failures,
                last_failure_type=r.last_failure_type,
                top_factors=_factors_from_json(r.top_factors),
            )
        )

    return PredictionListOut(
        run_date=latest_run,
        model_version=rows[0].model_version if rows else None,
        horizon_days=int(cfg.horizon_days),
        red=counts["red"],
        orange=counts["orange"],
        green=counts["green"],
        total=len(rows),
        predictions=preds,
    )


# ---------- Read path: one machine's detail ----------
@router.get("/machine/{equipment_id}", response_model=MachineRiskDetailOut)
def machine_detail(equipment_id: int, _: AdminUser, db: DbSession, history_runs: int = 20) -> MachineRiskDetailOut:
    eq = db.scalar(
        select(Equipment).options(joinedload(Equipment.line).joinedload(Line.project)).where(Equipment.id == equipment_id)
    )
    if eq is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found")

    cfg = get_or_create_config(db)
    horizon = int(cfg.horizon_days)
    now = datetime.now(timezone.utc)

    failures = load_failures_by_machine(db, [equipment_id]).get(equipment_id, [])
    # Park-median MTBF for a consistent cold-start fallback with the list view.
    # TODO(scale): this loads the WHOLE corrective corpus on every modal open,
    # just to take a median — O(all interventions) to render one machine. It is
    # the reason this endpoint hung for minutes before segments were eager-loaded.
    # The median changes only when the nightly scoring job runs; cache it on
    # PredictionConfig (or compute it in that job) instead of recomputing here.
    all_feats = [
        build_features(evs, as_of=now, horizon_days=horizon)
        for evs in load_failures_by_machine(db).values()
    ]
    mtbfs = sorted(f.mtbf_days for f in all_feats if f.mtbf_days is not None)
    park_median = mtbfs[len(mtbfs) // 2] if mtbfs else None
    feat = build_features(failures, as_of=now, horizon_days=horizon, park_median_mtbf=park_median)

    # Live score + factors (using the current champion if any) so the detail view
    # reflects the same model the list does.
    champion = load_champion_model(db, cfg)
    if champion is not None:
        score = champion.predict_proba_one(feat)
        factors = champion.factors(feat)
        model_version = champion.version
    else:
        score = feat.l1_score
        factors = _l1_factors(feat, horizon)
        model_version = "L1-weibull"

    from ..predictive.engine import risk_level as _rl
    level = _rl(score, float(cfg.red_threshold), float(cfg.orange_threshold))

    # Failure history (corrective interventions, most recent first).
    ivs = list(
        db.scalars(
            select(Intervention)
            # repair_hours below reads repair_time_seconds, which walks the lazy
            # `segments` relationship — without this, 50 extra round trips.
            .options(selectinload(Intervention.segments))
            .where(Intervention.equipment_id == equipment_id, Intervention.status == InterventionStatus.finished)
            .order_by(Intervention.stop_time.desc())
            .limit(50)
        )
    )
    history = [
        FailureHistoryRow(
            date=iv.date,
            stop_time=iv.stop_time,
            failure_type=iv.failure_type,
            downtime_hours=round((iv.downtime_seconds or 0) / 3600.0, 2) if iv.downtime_seconds else None,
            repair_hours=round((iv.repair_time_seconds or 0) / 3600.0, 2) if iv.repair_time_seconds else None,
        )
        for iv in ivs
    ]

    # Score trend over recent runs.
    score_rows = list(
        db.scalars(
            select(Prediction)
            .where(Prediction.equipment_id == equipment_id)
            .order_by(Prediction.run_date.desc())
            .limit(max(1, min(history_runs, 100)))
        )
    )
    score_history = [
        ScoreHistoryRow(run_date=p.run_date, score=float(p.score), risk_level=p.risk_level, model_version=p.model_version)
        for p in reversed(score_rows)
    ]
    latest_run = score_rows[0].run_date if score_rows else None

    return MachineRiskDetailOut(
        equipment_id=eq.id,
        equipment_name=eq.name,
        line_name=eq.line.name,
        project_name=eq.line.project.name,
        score=round(float(score), 4),
        risk_level=level,
        horizon_days=horizon,
        model_version=model_version,
        run_date=latest_run,
        mtbf_days=round(feat.mtbf_days, 1) if feat.mtbf_days is not None else None,
        days_since_last_failure=(
            round(feat.days_since_last_failure, 1) if feat.days_since_last_failure is not None else None
        ),
        n_failures=feat.n_failures,
        last_failure_type=feat.last_failure_type,
        top_factors=[RiskFactor(factor=f.factor, value=f.value, contribution=f.contribution) for f in factors],
        failure_history=history,
        score_history=score_history,
    )


# ---------- Write path: manual recompute (FR-05) ----------
@router.post("/recompute", response_model=RecomputeResult)
def recompute(_: AdminUser, db: DbSession) -> RecomputeResult:
    run_date, model_version, results = run_scoring(db)
    counts = {"red": 0, "orange": 0, "green": 0}
    for r in results:
        counts[r.risk_level] = counts.get(r.risk_level, 0) + 1
    return RecomputeResult(
        run_date=run_date,
        model_version=model_version,
        horizon_days=results[0].horizon_days if results else DEFAULT_HORIZON_DAYS,
        machines_scored=len(results),
        red=counts["red"],
        orange=counts["orange"],
        green=counts["green"],
    )


# ---------- Config (thresholds / horizon — FR-02) ----------
@router.get("/config", response_model=PredictionConfigOut)
def get_config(_: AdminUser, db: DbSession) -> PredictionConfigOut:
    return _config_out(db, get_or_create_config(db))


@router.put("/config", response_model=PredictionConfigOut)
def update_config(payload: PredictionConfigIn, _: AdminUser, db: DbSession) -> PredictionConfigOut:
    if payload.orange_threshold >= payload.red_threshold:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "orange_threshold must be below red_threshold")
    cfg = get_or_create_config(db)
    cfg.red_threshold = payload.red_threshold
    cfg.orange_threshold = payload.orange_threshold
    cfg.horizon_days = payload.horizon_days
    db.commit()
    db.refresh(cfg)
    return _config_out(db, cfg)


# ---------- Backtest (P4) ----------
@router.post("/backtest", response_model=BacktestReportOut)
def run_backtest(_: AdminUser, db: DbSession, top_k: int = 10) -> BacktestReportOut:
    cfg = get_or_create_config(db)
    report = bt.run_backtest(db, horizon_days=int(cfg.horizon_days), top_k=max(1, min(top_k, 50)))
    return BacktestReportOut(
        model_version=report.model_version,
        horizon_days=report.horizon_days,
        top_k=report.top_k,
        base_rate=report.base_rate,
        precision_at_k=report.precision_at_k,
        recall=report.recall,
        lift=report.lift,
        meets_target=report.meets_target,
        n_cases=report.n_cases,
        n_failures=report.n_failures,
        folds=[BacktestFoldOut(**vars(f)) for f in report.folds],
    )


# ---------- Train Level 2 + champion/challenger (P6, FR-10) ----------
@router.post("/train", response_model=TrainResultOut)
def train_model(_: AdminUser, db: DbSession) -> TrainResultOut:
    cfg = get_or_create_config(db)
    horizon = int(cfg.horizon_days)

    model, result = ml_mod.train(db, horizon_days=horizon)
    if model is None or result is None:
        return TrainResultOut(trained=False, message="Not enough data / positive cases to train a Level 2 model. Level 1 remains champion.")

    # Champion/challenger: compare L2 vs L1 on the same backtest.
    l1_report = bt.run_backtest(db, horizon_days=horizon, top_k=10, model_version="L1-weibull")
    l2_report = bt.run_backtest(
        db, horizon_days=horizon, top_k=10,
        scorer=lambda feat: model.predict_proba_one(feat),
        model_version=result.version,
    )

    # Register the Level 2 model version (FR-06).
    metrics = {
        "cv_roc_auc": result.cv_roc_auc,
        "backtest_lift": l2_report.lift,
        "backtest_precision_at_10": l2_report.precision_at_k,
        "feature_importances": result.feature_importances,
    }
    mv = ModelVersion(
        name=result.version,
        level=2,
        algorithm=result.algorithm,
        is_champion=False,
        metrics=json.dumps(metrics),
        artifact_path=result.artifact_path,
        notes=f"Trained on {result.n_rows} rows ({result.n_positive} positive).",
    )
    db.add(mv)
    db.commit()
    db.refresh(mv)

    promoted = l2_report.lift > l1_report.lift
    if promoted:
        # Demote any existing champion, promote this one, point the config at it.
        for other in db.scalars(select(ModelVersion).where(ModelVersion.is_champion.is_(True))):
            other.is_champion = False
        mv.is_champion = True
        cfg.champion_model_version_id = mv.id
        db.commit()
    else:
        # L1 stays champion (the module still ships — FR-10).
        ensure_l1_model_version(db)
        cfg.champion_model_version_id = None
        db.commit()

    message = (
        f"Level 2 ({result.algorithm}) promoted to champion: lift {l2_report.lift}× beats Level 1 {l1_report.lift}×."
        if promoted
        else f"Level 2 ({result.algorithm}) did not beat Level 1 (lift {l2_report.lift}× ≤ {l1_report.lift}×). Level 1 remains champion."
    )
    if result.save_error and promoted:
        # Usable immediately (it is already in memory and just became
        # champion), but it was never written to disk — so it will not survive
        # a restart, and `champion_available` will report False from that
        # point on. Telling the admin now, in the response to the action they
        # just took, beats letting them discover it later on the config screen.
        message += (
            f" Warning: the model file could not be saved ({result.save_error}) — "
            "it will be lost on the next restart or redeploy."
        )

    return TrainResultOut(
        trained=True,
        promoted=promoted,
        message=message,
        algorithm=result.algorithm,
        version=result.version,
        cv_roc_auc=result.cv_roc_auc,
        n_rows=result.n_rows,
        n_positive=result.n_positive,
        l1_lift=l1_report.lift,
        l2_lift=l2_report.lift,
        feature_importances=result.feature_importances,
    )


# ---------- Model registry (FR-06) ----------
@router.get("/models", response_model=list[ModelVersionOut])
def list_models(_: AdminUser, db: DbSession) -> list[ModelVersion]:
    return list(db.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc())))


# ---------- Synthetic data generation (P1) ----------
@router.post("/generate-synthetic", response_model=GenerateSyntheticOut)
def generate_synthetic(payload: GenerateSyntheticIn, _: AdminUser, db: DbSession) -> GenerateSyntheticOut:
    if has_any_data(db) and not payload.force:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Database already contains data. Pass force=true to generate synthetic data anyway "
            "(this mixes synthetic with existing records).",
        )
    summary = generate(
        db,
        months=payload.months,
        seed=payload.seed,
        n_projects=payload.n_projects,
        lines_per_project=payload.lines_per_project,
        equipment_per_line=payload.equipment_per_line,
        n_technicians=payload.n_technicians,
        target_interventions=payload.target_interventions,
    )
    return GenerateSyntheticOut(**vars(summary))
