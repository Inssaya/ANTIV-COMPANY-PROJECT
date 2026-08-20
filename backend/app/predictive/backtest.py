# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Rolling-origin backtesting (Phase 4) — the credibility argument of the module.

The question backtesting answers: *do the machines we flag actually fail more
often than average?* We simulate history honestly (no future leakage):

    For each evaluation date D (walking month by month across the history):
      * Build each machine's features using ONLY failures before D.
      * Score every machine (Level 1, or a supplied Level 2 model).
      * Reveal the truth: did the machine fail within [D, D + horizon)?
      * The K highest-scored machines are the "flagged" set.

Metrics aggregated over all folds:
      * base_rate      — overall fraction of (machine, date) cases that failed.
      * precision@K    — of the flagged cases, the fraction that actually failed.
      * recall         — of the actual failures, the fraction we flagged.
      * lift           — precision@K ÷ base_rate. The headline number; the CDC
                         target is **≥ 2×** on the top-10 flagged machines.

Works identically on synthetic data and cleaned real history.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .engine import DEFAULT_HORIZON_DAYS, load_failures_by_machine
from .features import FailureEvent, build_features

# Score a (machine, date) case: L1 uses the pure conditional probability, a
# Level 2 model uses its calibrated proba. A scorer maps features → [0,1].
def _l1_scorer(feat) -> float:
    return feat.l1_score


@dataclass
class FoldResult:
    as_of: str
    n_machines: int
    n_failed: int
    base_rate: float
    top_k: int
    precision_at_k: float
    recall: float
    lift: float


@dataclass
class BacktestReport:
    model_version: str
    horizon_days: int
    top_k: int
    folds: list[FoldResult] = field(default_factory=list)
    # Aggregate (case-weighted) figures across all folds.
    base_rate: float = 0.0
    precision_at_k: float = 0.0
    recall: float = 0.0
    lift: float = 0.0
    n_cases: int = 0
    n_failures: int = 0

    @property
    def meets_target(self) -> bool:
        """The CDC acceptance bar: lift ≥ 2× over the base failure rate."""
        return self.lift >= 2.0


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _failed_within(failures: list[FailureEvent], start: datetime, horizon_days: int) -> bool:
    end = start + timedelta(days=horizon_days)
    return any(start <= _as_utc(f.stop_time) < end for f in failures)


def _fold_dates(all_times: list[datetime], step_days: int, horizon_days: int) -> list[datetime]:
    """Monthly evaluation origins, leaving room for a full horizon of "future"
    truth after the last origin and some history before the first."""
    if not all_times:
        return []
    lo, hi = min(all_times), max(all_times)
    # Start one step in (so machines have some history), stop one horizon before hi.
    start = lo + timedelta(days=step_days)
    last = hi - timedelta(days=horizon_days)
    dates: list[datetime] = []
    d = start
    while d <= last:
        dates.append(d)
        d = d + timedelta(days=step_days)
    return dates


def run_backtest(
    db: Session,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    top_k: int = 10,
    step_days: int = 30,
    scorer=None,
    model_version: str = "L1-weibull",
) -> BacktestReport:
    """Rolling-origin backtest over the whole history in the DB.

    ``scorer`` maps a MachineFeatures → score in [0,1]; defaults to the Level 1
    conditional probability. Pass a Level 2 model's scorer to compare (P6).
    """
    scorer = scorer or _l1_scorer
    failures_by_machine = load_failures_by_machine(db)
    if not failures_by_machine:
        return BacktestReport(model_version=model_version, horizon_days=horizon_days, top_k=top_k)

    all_times = [_as_utc(f.stop_time) for evs in failures_by_machine.values() for f in evs]
    fold_dates = _fold_dates(all_times, step_days, horizon_days)

    folds: list[FoldResult] = []
    agg_cases = agg_failures = agg_flag_hits = agg_flagged = agg_recall_hits = 0

    for as_of in fold_dates:
        machine_ids = list(failures_by_machine.keys())
        # Park-median MTBF for cold-start fallback, computed at this fold.
        prelim = [
            build_features(failures_by_machine[mid], as_of=as_of, horizon_days=horizon_days)
            for mid in machine_ids
        ]
        mtbfs = [f.mtbf_days for f in prelim if f.mtbf_days is not None]
        park_median = float(sorted(mtbfs)[len(mtbfs) // 2]) if mtbfs else None

        scored: list[tuple[int, float, bool]] = []  # (machine_id, score, actually_failed)
        for mid in machine_ids:
            feat = build_features(
                failures_by_machine[mid], as_of=as_of, horizon_days=horizon_days, park_median_mtbf=park_median
            )
            score = scorer(feat)
            failed = _failed_within(failures_by_machine[mid], as_of, horizon_days)
            scored.append((mid, score, failed))

        n = len(scored)
        n_failed = sum(1 for _, _, f in scored if f)
        if n == 0:
            continue
        base_rate = n_failed / n

        scored.sort(key=lambda t: t[1], reverse=True)
        k = min(top_k, n)
        flagged = scored[:k]
        hits = sum(1 for _, _, f in flagged if f)
        precision = hits / k if k else 0.0
        recall = hits / n_failed if n_failed else 0.0
        lift = (precision / base_rate) if base_rate > 0 else 0.0

        folds.append(
            FoldResult(
                as_of=as_of.date().isoformat(),
                n_machines=n,
                n_failed=n_failed,
                base_rate=round(base_rate, 4),
                top_k=k,
                precision_at_k=round(precision, 4),
                recall=round(recall, 4),
                lift=round(lift, 3),
            )
        )
        agg_cases += n
        agg_failures += n_failed
        agg_flagged += k
        agg_flag_hits += hits
        agg_recall_hits += hits

    agg_base = agg_failures / agg_cases if agg_cases else 0.0
    agg_prec = agg_flag_hits / agg_flagged if agg_flagged else 0.0
    agg_recall = agg_recall_hits / agg_failures if agg_failures else 0.0
    agg_lift = (agg_prec / agg_base) if agg_base > 0 else 0.0

    return BacktestReport(
        model_version=model_version,
        horizon_days=horizon_days,
        top_k=top_k,
        folds=folds,
        base_rate=round(agg_base, 4),
        precision_at_k=round(agg_prec, 4),
        recall=round(agg_recall, 4),
        lift=round(agg_lift, 3),
        n_cases=agg_cases,
        n_failures=agg_failures,
    )
