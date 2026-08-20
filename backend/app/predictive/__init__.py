# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Predictive Maintenance Module — failure risk scoring.

Two engine levels (see CahierDesCharges.md):
  * Level 1 (statistical): transparent MTBF / MTTR / Weibull reliability math.
  * Level 2 (ML): a classifier promoted only if it beats Level 1 in backtesting.

Design mirrors the KPI split already used in this codebase:
  * ``reliability.py`` / ``features.py`` are PURE (no DB) and exhaustively unit
    tested, exactly like ``app/kpi.py``.
  * ``engine.py`` / ``service.py`` are the DATA layer that loads interventions and
    persists predictions, exactly like ``routers/kpi.py``.

Everything runs on-premise on the LAN deployment; no runtime network calls.
"""
