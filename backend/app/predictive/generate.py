# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""CLI entry point for the synthetic data generator (Phase 1).

Usage (inside the app container):
    python -m app.predictive.generate --months 24 --seed 42
    python -m app.predictive.generate --months 24 --seed 42 --force

By default it refuses to run against a database that already holds data, so it can
never clobber real production history by accident. Pass --force to override (dev
databases only).
"""
from __future__ import annotations

import argparse
import sys

from ..database import SessionLocal
from .generator import GenSummary, generate, has_any_data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic maintenance history.")
    parser.add_argument("--months", type=int, default=24, help="Months of history (default 24).")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for reproducibility (default 42).")
    parser.add_argument("--force", action="store_true", help="Run even if the DB already has data.")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        if has_any_data(db) and not args.force:
            print(
                "Database already contains data. Refusing to generate synthetic data "
                "without --force (this would mix synthetic and real records).",
                file=sys.stderr,
            )
            return 2
        summary: GenSummary = generate(db, months=args.months, seed=args.seed)
    finally:
        db.close()

    print("Synthetic data generated:")
    print(f"  machines            : {summary.machines}")
    print(f"  interventions       : {summary.interventions} "
          f"({summary.corrective} corrective, {summary.preventive} preventive)")
    print(f"  problem machines    : {summary.problem_machines}")
    print(f"  degrading machines  : {summary.degrading_machines}")
    print(f"  pareto top-20% share: {summary.pareto_top20_share:.0%}")
    print(f"  span                : {summary.span_start} → {summary.span_end}")
    for w in summary.warnings:
        print(f"  ! warning: {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
