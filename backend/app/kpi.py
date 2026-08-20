# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Pure KPI math (unit-tested; no DB access here).

Formulas (implemented exactly as specified):
    operating_time   = n_shift x h_shift        (planned hours per machine per DAY,
                                                  scaled by the number of days in the period)
    MTTR             = sum(repair_time) / number of interventions
    MTBF             = operating_time / number of failures
    Availability (%) = MTBF / (MTBF + MTTR)
    Downtime rate    = sum(downtime) / operating_time

NOTE: availability is measured against PLANNED (shift-based) time, not
sensor-measured runtime — it is an approximation, and it is labelled as such
in the UI.
"""
from dataclasses import dataclass


def operating_hours(n_shift: int, h_shift: float, days: int) -> float:
    """Planned production hours for one machine over `days` calendar days."""
    return float(n_shift) * float(h_shift) * days


@dataclass
class KpiResult:
    interventions: int
    operating_hours: float
    mttr_minutes: float | None
    mtbf_hours: float | None
    availability_pct: float | None
    downtime_hours: float
    downtime_rate_pct: float | None


def compute_kpis(
    n_interventions: int,
    total_repair_seconds: float,
    total_downtime_seconds: float,
    operating_hours_: float,
) -> KpiResult:
    downtime_hours = total_downtime_seconds / 3600.0

    if operating_hours_ <= 0:
        # No planned time (e.g. equipment misconfigured): only MTTR is meaningful.
        mttr_min = (total_repair_seconds / n_interventions / 60.0) if n_interventions else None
        return KpiResult(n_interventions, 0.0, mttr_min, None, None, downtime_hours, None)

    downtime_rate = downtime_hours / operating_hours_ * 100.0

    if n_interventions == 0:
        # No failures in the period: MTBF is unbounded, availability is 100%.
        return KpiResult(0, operating_hours_, None, None, 100.0, downtime_hours, downtime_rate)

    mttr_hours = total_repair_seconds / n_interventions / 3600.0
    mtbf_hours = operating_hours_ / n_interventions
    availability = mtbf_hours / (mtbf_hours + mttr_hours) * 100.0

    return KpiResult(
        interventions=n_interventions,
        operating_hours=operating_hours_,
        mttr_minutes=mttr_hours * 60.0,
        mtbf_hours=mtbf_hours,
        availability_pct=availability,
        downtime_hours=downtime_hours,
        downtime_rate_pct=downtime_rate,
    )
