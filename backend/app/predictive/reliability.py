# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Pure reliability engineering math for the Level 1 risk engine (no DB access).

This module is the statistical heart of the predictive module and — like
``app/kpi.py`` — contains only pure functions so it can be unit-tested
exhaustively and never breaks silently.

The central quantity is the **conditional probability of failure in the next
`horizon` days**, given how long the machine has already survived since its last
failure. This is the classical reliability question:

    P(fail within next h days | survived t days already)
        = [F(t + h) - F(t)] / [1 - F(t)]           (F = failure CDF)

We model inter-failure times with a two-parameter **Weibull** distribution
(shape k, scale λ) fitted per machine from its history — the standard choice in
reliability engineering because it captures both random failures (k≈1, constant
hazard) and wear-out / degradation (k>1, increasing hazard). When a machine has
too little history to fit a Weibull, callers fall back to an exponential model
built from the park-median MTBF (see ``engine.py``).

All times are in **days** (floats). Scores are probabilities in [0, 1].
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import stats

# Below this many inter-failure intervals a Weibull fit is unstable; callers
# should fall back to an exponential (constant-hazard) model instead.
MIN_INTERVALS_FOR_WEIBULL = 4


def mtbf_days(interfailure_days: list[float]) -> float | None:
    """Mean Time Between Failures, in days = mean of inter-failure intervals.

    Returns ``None`` when there are no complete intervals (0 or 1 failure).
    """
    if not interfailure_days:
        return None
    return float(np.mean(interfailure_days))


def mttr_hours(repair_hours: list[float]) -> float | None:
    """Mean Time To Repair, in hours = mean repair duration. ``None`` if empty."""
    if not repair_hours:
        return None
    return float(np.mean(repair_hours))


@dataclass(frozen=True)
class WeibullFit:
    """A fitted Weibull(shape k, scale λ). ``method`` records how it was obtained
    so explainability can distinguish a real fit from a fallback."""

    shape: float  # k  — >1 means wear-out (hazard rises with age)
    scale: float  # λ  — characteristic life, in days
    method: str  # "weibull" | "exponential_fallback"

    @property
    def mean(self) -> float:
        """Distribution mean (theoretical MTBF), in days."""
        return float(self.scale * math.gamma(1.0 + 1.0 / self.shape))


def fit_weibull(interfailure_days: list[float]) -> WeibullFit | None:
    """Fit a 2-parameter Weibull to inter-failure intervals (location fixed at 0).

    Returns ``None`` when there is not enough data for a stable fit; the caller is
    expected to fall back to :func:`exponential_from_mtbf`.
    """
    clean = [d for d in interfailure_days if d is not None and d > 0]
    if len(clean) < MIN_INTERVALS_FOR_WEIBULL:
        return None
    try:
        # floc=0 pins the location so we get the standard 2-parameter Weibull.
        shape, loc, scale = stats.weibull_min.fit(clean, floc=0)
    except Exception:
        return None
    if not (math.isfinite(shape) and math.isfinite(scale)) or shape <= 0 or scale <= 0:
        return None
    return WeibullFit(shape=float(shape), scale=float(scale), method="weibull")


def exponential_from_mtbf(mtbf: float) -> WeibullFit:
    """Constant-hazard (memoryless) fallback: a Weibull with shape k=1, whose mean
    equals the supplied MTBF. Used for machines with too little history to fit."""
    scale = max(float(mtbf), 1e-6)  # exp mean == scale when k=1
    return WeibullFit(shape=1.0, scale=scale, method="exponential_fallback")


def conditional_failure_probability(fit: WeibullFit, elapsed_days: float, horizon_days: float) -> float:
    """P(fail within `horizon_days` | already survived `elapsed_days`).

    Uses the survival function S = 1 - F:  P = 1 - S(t+h)/S(t).
    Clamped to [0, 1]; robust to the S(t)≈0 tail (returns ~1 for a machine that
    has vastly outlived its characteristic life).
    """
    t = max(0.0, float(elapsed_days))
    h = max(0.0, float(horizon_days))
    if h == 0:
        return 0.0
    k, lam = fit.shape, fit.scale
    # Weibull survival S(x) = exp(-(x/λ)^k). Work in log-space for stability.
    def neg_log_surv(x: float) -> float:  # = (x/λ)^k  (>= 0)
        return (x / lam) ** k

    a = neg_log_surv(t)
    b = neg_log_surv(t + h)
    # P = 1 - exp(-(b - a)). b >= a always (monotone), so exponent <= 0.
    prob = 1.0 - math.exp(-(b - a))
    if not math.isfinite(prob):
        return 1.0
    return min(1.0, max(0.0, prob))


def hazard_ratio(fit: WeibullFit, elapsed_days: float) -> float:
    """How elevated the instantaneous failure hazard is right now versus the
    machine's own average hazard (=1/mean). >1 means "overdue / degrading",
    which is a headline explainability factor for the maintenance team.

    Weibull hazard h(t) = (k/λ)(t/λ)^(k-1); average hazard ≈ 1/mean.
    """
    k, lam = fit.shape, fit.scale
    t = max(1e-6, float(elapsed_days))
    inst = (k / lam) * (t / lam) ** (k - 1.0)
    avg = 1.0 / fit.mean if fit.mean > 0 else inst
    if avg <= 0:
        return 1.0
    return float(inst / avg)
