# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Pure reliability-math tests (no DB) — the correctness net for Level 1 scoring,
mirroring how test_kpi.py guards the KPI formulas."""
import numpy as np
import pytest

from app.predictive.reliability import (
    MIN_INTERVALS_FOR_WEIBULL,
    conditional_failure_probability,
    exponential_from_mtbf,
    fit_weibull,
    hazard_ratio,
    mtbf_days,
    mttr_hours,
)


def test_mtbf_and_mttr_basic():
    assert mtbf_days([10, 20, 30]) == 20.0
    assert mttr_hours([1, 2, 3]) == 2.0


def test_mtbf_mttr_empty_returns_none():
    assert mtbf_days([]) is None
    assert mttr_hours([]) is None


def test_fit_weibull_needs_enough_data():
    assert fit_weibull([5, 6, 7]) is None  # fewer than MIN_INTERVALS_FOR_WEIBULL
    assert len([5, 6, 7]) < MIN_INTERVALS_FOR_WEIBULL


def test_fit_weibull_recovers_known_shape():
    # Sample from a known Weibull; the fit should land near the true parameters.
    rng = np.random.default_rng(42)
    true_shape, true_scale = 2.0, 20.0
    sample = (true_scale * rng.weibull(true_shape, size=4000)).tolist()
    fit = fit_weibull(sample)
    assert fit is not None
    assert fit.method == "weibull"
    assert abs(fit.shape - true_shape) < 0.2
    assert abs(fit.scale - true_scale) < 2.0
    # Theoretical mean ≈ sample mean.
    assert abs(fit.mean - float(np.mean(sample))) < 2.0


def test_exponential_fallback_mean_equals_mtbf():
    fit = exponential_from_mtbf(15.0)
    assert fit.method == "exponential_fallback"
    assert fit.shape == 1.0
    assert abs(fit.mean - 15.0) < 1e-6  # exp mean == scale when k=1


def test_conditional_probability_is_a_valid_probability():
    fit = exponential_from_mtbf(10.0)
    p = conditional_failure_probability(fit, elapsed_days=5, horizon_days=7)
    assert 0.0 <= p <= 1.0


def test_conditional_probability_zero_horizon_is_zero():
    fit = exponential_from_mtbf(10.0)
    assert conditional_failure_probability(fit, elapsed_days=5, horizon_days=0) == 0.0


def test_memoryless_exponential_ignores_elapsed_time():
    # For k=1 (exponential) the conditional probability must NOT depend on how
    # long the machine has already survived — the defining memoryless property.
    fit = exponential_from_mtbf(10.0)
    p_fresh = conditional_failure_probability(fit, elapsed_days=0, horizon_days=7)
    p_old = conditional_failure_probability(fit, elapsed_days=100, horizon_days=7)
    assert abs(p_fresh - p_old) < 1e-9


def test_wearout_probability_rises_with_elapsed_time():
    # For a wear-out machine (k>1) the longer it has run since the last failure,
    # the more likely it is to fail next week — monotonically increasing.
    from app.predictive.reliability import WeibullFit

    fit = WeibullFit(shape=2.5, scale=20.0, method="weibull")
    probs = [conditional_failure_probability(fit, e, horizon_days=7) for e in (0, 5, 10, 20, 40)]
    assert probs == sorted(probs)
    assert probs[-1] > probs[0]


def test_hazard_ratio_flags_overdue_machine():
    from app.predictive.reliability import WeibullFit

    fit = WeibullFit(shape=2.5, scale=20.0, method="weibull")
    # A machine that has run far past its characteristic life is "overdue".
    assert hazard_ratio(fit, elapsed_days=40) > 1.0
    # A freshly repaired wear-out machine has a below-average hazard.
    assert hazard_ratio(fit, elapsed_days=1) < 1.0


def test_conditional_probability_saturates_for_far_overdue():
    from app.predictive.reliability import WeibullFit

    fit = WeibullFit(shape=3.0, scale=10.0, method="weibull")
    p = conditional_failure_probability(fit, elapsed_days=200, horizon_days=7)
    assert p == pytest.approx(1.0, abs=1e-6)
