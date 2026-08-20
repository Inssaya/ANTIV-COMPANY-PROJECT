# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Pure feature-engineering tests (no DB): no future leakage, correct windows,
cold-start handling, degradation trend."""
from datetime import datetime, timedelta, timezone

from app.predictive.features import (
    FEATURE_NAMES,
    FailureEvent,
    build_features,
    failure_rate_trend,
    interfailure_intervals,
)

NOW = datetime(2026, 7, 1, tzinfo=timezone.utc)


def _failures(days_ago: list[int], ftype: str = "Mechanical") -> list[FailureEvent]:
    return [FailureEvent(stop_time=NOW - timedelta(days=d), repair_hours=2.0, failure_type=ftype) for d in days_ago]


def test_interfailure_intervals_in_days():
    t = [NOW - timedelta(days=30), NOW - timedelta(days=20), NOW - timedelta(days=5)]
    assert interfailure_intervals(t) == [10.0, 15.0]


def test_no_future_leakage():
    # A failure AFTER as_of must be invisible.
    failures = [FailureEvent(stop_time=NOW + timedelta(days=3))] + _failures([10, 40])
    f = build_features(failures, as_of=NOW, horizon_days=7)
    assert f.n_failures == 2  # the future one is excluded
    # days_since_last is measured from the most recent *visible* failure (10d ago)
    assert abs(f.days_since_last_failure - 10.0) < 1e-6


def test_rolling_window_counts():
    f = build_features(_failures([5, 20, 50, 100, 200]), as_of=NOW, horizon_days=7)
    assert f.failures_30d == 2  # 5, 20
    assert f.failures_90d == 3  # 5, 20, 50
    assert f.failures_180d == 4  # 5, 20, 50, 100


def test_cold_start_machine_gets_baseline_score():
    f = build_features([], as_of=NOW, horizon_days=7, park_median_mtbf=20.0)
    assert f.n_failures == 0
    assert f.mtbf_days is None
    assert f.weibull_method == "cold_start"
    assert 0.0 < f.l1_score < 1.0  # a defensible, non-degenerate baseline


def test_l1_score_is_a_probability():
    f = build_features(_failures([2, 12, 24, 40, 60, 85]), as_of=NOW, horizon_days=7)
    assert 0.0 <= f.l1_score <= 1.0


def test_vector_matches_feature_names_length():
    f = build_features(_failures([2, 12, 24, 40, 60, 85]), as_of=NOW, horizon_days=7)
    vec = f.vector()
    assert len(vec) == len(FEATURE_NAMES)
    assert all(isinstance(x, float) for x in vec)


def test_missing_features_use_sentinel():
    f = build_features([], as_of=NOW, horizon_days=7)
    vec = f.vector()
    # mtbf_days is the first feature and is None for a cold-start machine → -1.
    assert vec[FEATURE_NAMES.index("mtbf_days")] == -1.0


def test_trend_detects_acceleration():
    # 4 failures in the last 90d, 1 in the prior 90d → clearly degrading.
    recent = [5, 20, 45, 80]
    older = [130]
    trend = failure_rate_trend([NOW - timedelta(days=d) for d in recent + older], as_of=NOW, window_days=90)
    assert trend == 4.0


def test_trend_none_without_baseline():
    # Everything in the recent window, nothing before → cannot call it a trend.
    trend = failure_rate_trend([NOW - timedelta(days=d) for d in (5, 20, 45)], as_of=NOW, window_days=90)
    assert trend is None


def test_last_failure_type_recorded():
    failures = _failures([40], "Electrical") + _failures([5], "Pneumatic")
    f = build_features(failures, as_of=NOW, horizon_days=7)
    assert f.last_failure_type == "Pneumatic"  # most recent visible failure
