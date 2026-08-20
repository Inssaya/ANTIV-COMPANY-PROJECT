# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Unit tests for the KPI formulas (implemented exactly as specified)."""
import pytest

from app.kpi import compute_kpis, operating_hours


def test_operating_hours_is_n_shift_times_h_shift_per_day():
    # 3 shifts x 7.67 h over a 7-day week
    assert operating_hours(3, 7.67, 7) == pytest.approx(161.07)


def test_kpis_nominal_case():
    # 4 failures, 2 h total repair, 3 h total downtime, 112 planned hours
    r = compute_kpis(4, 2 * 3600, 3 * 3600, operating_hours(2, 8.0, 7))

    assert r.operating_hours == 112.0
    # MTTR = sum(repair) / n = 0.5 h = 30 min
    assert r.mttr_minutes == pytest.approx(30.0)
    # MTBF = operating / n = 28 h
    assert r.mtbf_hours == pytest.approx(28.0)
    # Availability = MTBF / (MTBF + MTTR) = 28 / 28.5
    assert r.availability_pct == pytest.approx(28 / 28.5 * 100)
    # Downtime rate = downtime / operating
    assert r.downtime_rate_pct == pytest.approx(3 / 112 * 100)
    assert r.downtime_hours == pytest.approx(3.0)


def test_kpis_no_failures_means_full_availability():
    r = compute_kpis(0, 0, 0, 100.0)
    assert r.availability_pct == 100.0
    assert r.mttr_minutes is None
    assert r.mtbf_hours is None
    assert r.downtime_rate_pct == 0.0


def test_kpis_zero_operating_time_degrades_gracefully():
    r = compute_kpis(2, 3600, 7200, 0.0)
    assert r.availability_pct is None
    assert r.mtbf_hours is None
    assert r.downtime_rate_pct is None
    assert r.mttr_minutes == pytest.approx(30.0)  # MTTR still meaningful


def test_kpis_single_long_failure():
    # One 4 h repair on a machine planned 8 h/day for 1 day
    r = compute_kpis(1, 4 * 3600, 5 * 3600, operating_hours(1, 8.0, 1))
    assert r.mtbf_hours == pytest.approx(8.0)
    assert r.mttr_minutes == pytest.approx(240.0)
    assert r.availability_pct == pytest.approx(8 / 12 * 100)
