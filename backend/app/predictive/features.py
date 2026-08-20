# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Pure feature engineering for the predictive module (no DB access).

One machine's failure history + an "as-of" date → a feature record. Keeping this
pure and shared means the Level 1 engine, the backtester and the Level 2 ML model
all see *exactly* the same inputs, so they can never silently disagree.

Terminology:
  * A "failure" here is a corrective (unplanned) intervention. Preventive
    interventions are excluded from reliability signals — they are not failures.
  * ``as_of`` is the moment we score from: only failures strictly before it are
    visible (no leakage from the future — critical for honest backtesting).

All datetimes are timezone-aware UTC (as stored on the wire); all durations are
in days unless a name says otherwise.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .reliability import (
    conditional_failure_probability,
    exponential_from_mtbf,
    fit_weibull,
    hazard_ratio,
    mtbf_days,
)

# The ordered list of ML feature names — the single source of truth for column
# order so training and inference vectors always line up (P6).
FEATURE_NAMES = [
    "mtbf_days",
    "days_since_last_failure",
    "failures_30d",
    "failures_90d",
    "failures_180d",
    "weibull_shape",
    "hazard_ratio",
    "trend_ratio",
    "l1_score",
]


@dataclass
class FailureEvent:
    """One corrective failure: when the machine stopped, and how long the repair
    took (hours). ``failure_type`` is kept for the "last failure type" factor."""

    stop_time: datetime
    repair_hours: float | None = None
    failure_type: str = "Other"


@dataclass
class MachineFeatures:
    """Feature record for one machine at one ``as_of`` moment."""

    mtbf_days: float | None
    days_since_last_failure: float | None
    failures_30d: int
    failures_90d: int
    failures_180d: int
    weibull_shape: float | None
    hazard_ratio: float | None
    trend_ratio: float | None  # recent failure rate ÷ older rate (>1 = degrading)
    l1_score: float  # the Level 1 conditional probability (also an ML feature)
    last_failure_type: str | None = None
    n_failures: int = 0
    weibull_method: str = "none"
    interfailure_days: list[float] = field(default_factory=list)

    def vector(self) -> list[float]:
        """Numeric feature vector in FEATURE_NAMES order (None → sentinel)."""
        raw = {
            "mtbf_days": self.mtbf_days,
            "days_since_last_failure": self.days_since_last_failure,
            "failures_30d": self.failures_30d,
            "failures_90d": self.failures_90d,
            "failures_180d": self.failures_180d,
            "weibull_shape": self.weibull_shape,
            "hazard_ratio": self.hazard_ratio,
            "trend_ratio": self.trend_ratio,
            "l1_score": self.l1_score,
        }
        # -1 is an explicit "not available" sentinel (all real features are >= 0).
        return [float(raw[name]) if raw[name] is not None else -1.0 for name in FEATURE_NAMES]


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def interfailure_intervals(failure_times: list[datetime]) -> list[float]:
    """Gaps between consecutive failures, in days. Input need not be sorted."""
    ordered = sorted(_as_utc(t) for t in failure_times)
    return [(b - a).total_seconds() / 86400.0 for a, b in zip(ordered, ordered[1:])]


def build_features(
    failures: list[FailureEvent],
    as_of: datetime,
    horizon_days: int,
    park_median_mtbf: float | None = None,
) -> MachineFeatures:
    """Compute one machine's feature record as of ``as_of``.

    ``park_median_mtbf`` seeds the exponential fallback for machines with too
    little history to fit a Weibull (cold start), so even brand-new machines get
    a non-degenerate score. When it is ``None`` we fall back to the machine's own
    MTBF, and finally to the horizon itself.
    """
    as_of = _as_utc(as_of)
    # Only failures strictly before as_of are visible (no future leakage).
    visible = sorted((f for f in failures if _as_utc(f.stop_time) < as_of), key=lambda f: _as_utc(f.stop_time))
    times = [_as_utc(f.stop_time) for f in visible]

    def within(days: float) -> int:
        cutoff = as_of.timestamp() - days * 86400.0
        return sum(1 for t in times if t.timestamp() >= cutoff)

    failures_30d, failures_90d, failures_180d = within(30), within(90), within(180)

    if not times:
        # Cold start: no history at all. Use the park median (or horizon) so the
        # machine still gets a defensible, non-zero baseline risk.
        base_mtbf = park_median_mtbf if park_median_mtbf and park_median_mtbf > 0 else float(horizon_days)
        fit = exponential_from_mtbf(base_mtbf)
        l1 = conditional_failure_probability(fit, elapsed_days=0.0, horizon_days=horizon_days)
        return MachineFeatures(
            mtbf_days=None,
            days_since_last_failure=None,
            failures_30d=0,
            failures_90d=0,
            failures_180d=0,
            weibull_shape=None,
            hazard_ratio=None,
            trend_ratio=None,
            l1_score=l1,
            last_failure_type=None,
            n_failures=0,
            weibull_method="cold_start",
        )

    last = times[-1]
    days_since_last = (as_of - last).total_seconds() / 86400.0
    intervals = interfailure_intervals(times)
    mtbf = mtbf_days(intervals)

    fit = fit_weibull(intervals)
    if fit is None:
        base_mtbf = mtbf or park_median_mtbf or float(horizon_days)
        fit = exponential_from_mtbf(base_mtbf)

    l1 = conditional_failure_probability(fit, elapsed_days=days_since_last, horizon_days=horizon_days)
    hz = hazard_ratio(fit, elapsed_days=days_since_last)
    trend = failure_rate_trend(times, as_of)

    return MachineFeatures(
        mtbf_days=mtbf,
        days_since_last_failure=days_since_last,
        failures_30d=failures_30d,
        failures_90d=failures_90d,
        failures_180d=failures_180d,
        weibull_shape=fit.shape,
        hazard_ratio=hz,
        trend_ratio=trend,
        l1_score=l1,
        last_failure_type=visible[-1].failure_type,
        n_failures=len(times),
        weibull_method=fit.method,
        interfailure_days=intervals,
    )


def failure_rate_trend(failure_times: list[datetime], as_of: datetime, window_days: int = 90) -> float | None:
    """Degradation signal: failures in the last `window` ÷ the window before it.

    >1 means failures are accelerating (machine getting worse). Returns ``None``
    when there is not enough history in the older window to compare against.
    """
    as_of = _as_utc(as_of)
    recent_cut = as_of.timestamp() - window_days * 86400.0
    older_cut = as_of.timestamp() - 2 * window_days * 86400.0
    recent = sum(1 for t in failure_times if _as_utc(t).timestamp() >= recent_cut)
    older = sum(1 for t in failure_times if older_cut <= _as_utc(t).timestamp() < recent_cut)
    if older == 0:
        return None  # not enough baseline to call it a trend
    return recent / older
