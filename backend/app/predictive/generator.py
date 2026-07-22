"""Synthetic maintenance-history generator (Phase 1).

Produces a realistic, reproducible 24-month dataset written **directly into the
production schema** (projects → lines → equipment → interventions → segments), so
every downstream module (features, engine, backtest, ML) runs unchanged when the
real data eventually replaces it. This is the "synthetic-first" strategy from the
cahier des charges: build and demo the whole pipeline without ever touching
production data.

Statistical structure baked in (so the pipeline has something learnable):
  * 40-60 machines across several production lines / families.
  * Per-machine Weibull inter-failure times: MTBF 10-45 days, shape 1.2-2.5.
  * Failure taxonomy with realistic frequency ratios.
  * MTTR drawn from a lognormal (≈0.5-8 h), varying by failure type.
  * Preventive interventions interleaved with corrective ones.
  * Pareto: ~20 % of machines produce ~80 % of failures ("problem machines").
  * A degrading subset whose failure rate rises over time (the ML signal).

Everything is driven by a single seeded ``numpy`` RNG, so a given
(seed, months) pair always yields byte-identical data (NFR-05, reproducibility).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    Equipment,
    Intervention,
    InterventionKind,
    InterventionSegment,
    InterventionStatus,
    Line,
    Project,
    User,
    UserRole,
)
from ..security import hash_password

# Failure taxonomy with realistic corrective-failure frequency ratios (must match
# the seeded failure_types; "Preventive" is handled separately as planned work).
CORRECTIVE_TAXONOMY: dict[str, float] = {
    "Mechanical": 0.34,
    "Electrical": 0.24,
    "Pneumatic": 0.14,
    "Electronic": 0.11,
    "Software / PLC": 0.09,
    "Tooling": 0.08,
}
# Median repair hours per failure type (lognormal medians; spread applied per draw).
REPAIR_MEDIAN_HOURS: dict[str, float] = {
    "Mechanical": 2.5,
    "Electrical": 1.5,
    "Pneumatic": 1.0,
    "Electronic": 3.0,
    "Software / PLC": 1.2,
    "Tooling": 0.8,
}

# Synthetic org layout: project -> lines -> (family -> machine name prefixes).
SYNTH_PROJECTS = {
    "VW270": ["Assembly A", "Assembly B", "Crimping"],
    "BMW G60": ["Welding", "Testing"],
}
MACHINE_FAMILIES = ["CRIMPMATIC", "PRESS", "WELDER", "TESTER", "ROBOT", "CONVEYOR"]


@dataclass
class GenSummary:
    """What the generator produced — returned to the API for a sanity check."""

    machines: int
    interventions: int
    corrective: int
    preventive: int
    problem_machines: int
    degrading_machines: int
    pareto_top20_share: float  # fraction of failures from the top 20% of machines
    months: int
    seed: int
    span_start: str
    span_end: str
    warnings: list[str] = field(default_factory=list)


@dataclass
class _MachineProfile:
    equipment: Equipment
    mtbf_days: float
    shape: float
    is_problem: bool
    is_degrading: bool


def has_any_data(db: Session) -> bool:
    """True if the DB already holds equipment or interventions — the guard the
    admin endpoint uses to refuse overwriting real data without ``force``."""
    eq = db.scalar(select(func.count()).select_from(Equipment))
    iv = db.scalar(select(func.count()).select_from(Intervention))
    return bool((eq or 0) > 0 or (iv or 0) > 0)


def _lognormal_hours(rng: np.random.Generator, median: float) -> float:
    """Repair time (h) from a lognormal with the given median, clamped to 0.25-12h."""
    sigma = 0.6  # spread on the log scale
    val = float(rng.lognormal(mean=math.log(median), sigma=sigma))
    return min(12.0, max(0.25, val))


def _ensure_synthetic_users(db: Session, rng: np.random.Generator, n: int = 6) -> list[User]:
    """Create (or reuse) a handful of technician accounts to attribute work to."""
    techs: list[User] = []
    for i in range(1, n + 1):
        matricule = f"SYN{i:03d}"
        user = db.scalar(select(User).where(User.matricule == matricule))
        if user is None:
            user = User(
                full_name=f"Synthetic Tech {i}",
                matricule=matricule,
                email=f"syntech{i}@synthetic.local",
                password_hash=hash_password("synthetic"),
                role=UserRole.technician,
                is_active=True,
            )
            db.add(user)
        techs.append(user)
    db.flush()
    return techs


def _build_park(db: Session, rng: np.random.Generator) -> list[_MachineProfile]:
    """Create the projects/lines/equipment and assign each machine a reliability
    profile (MTBF, Weibull shape, problem/degrading flags with Pareto structure)."""
    # Decide the machine count up front so Pareto/degrading subsets are exact.
    n_machines = int(rng.integers(40, 61))
    n_problem = max(1, round(n_machines * 0.2))  # ~20% problem machines
    n_degrading = max(1, round(n_machines * 0.25))
    problem_idx = set(rng.choice(n_machines, size=n_problem, replace=False).tolist())
    degrading_idx = set(rng.choice(n_machines, size=n_degrading, replace=False).tolist())

    # Materialize the org skeleton.
    lines: list[Line] = []
    for pname, lnames in SYNTH_PROJECTS.items():
        project = Project(name=pname)
        db.add(project)
        db.flush()
        for lname in lnames:
            line = Line(name=lname, project_id=project.id)
            db.add(line)
            db.flush()
            lines.append(line)

    profiles: list[_MachineProfile] = []
    for idx in range(n_machines):
        line = lines[idx % len(lines)]
        family = MACHINE_FAMILIES[idx % len(MACHINE_FAMILIES)]
        is_problem = idx in problem_idx
        # Problem machines fail far more often (short MTBF); the rest are much
        # healthier. A wide, clean separation is what gives the ranking real
        # "lift" — the ~20% problem machines produce the bulk of the failures
        # (Pareto), and their higher Weibull shape makes their failures more
        # predictable (wear-out), which is exactly the signal the model exploits.
        if is_problem:
            mtbf = float(rng.uniform(10, 18))
            shape = float(rng.uniform(2.0, 2.6))  # strong wear-out → predictable
        else:
            mtbf = float(rng.uniform(45, 90))
            shape = float(rng.uniform(1.1, 1.6))  # closer to random failures
        eq = Equipment(
            name=f"{family} {idx + 1:02d}",
            line_id=line.id,
            n_shift=int(rng.integers(1, 4)),
            h_shift=round(float(rng.choice([7.5, 7.67, 8.0])), 2),
            is_active=True,
            serial_no=f"SN-{family[:3]}-{idx + 1:04d}",
            manufacturer=rng.choice(["Schunk", "Komax", "TE", "Kuka", "Festo"]),
            model=f"{family[:2]}-{rng.integers(100, 999)}",
        )
        db.add(eq)
        db.flush()
        profiles.append(
            _MachineProfile(
                equipment=eq,
                mtbf_days=mtbf,
                shape=shape,
                is_problem=is_problem,
                is_degrading=idx in degrading_idx,
            )
        )
    return profiles


def _weibull_scale_for_mtbf(mtbf: float, shape: float) -> float:
    """Weibull scale λ such that the distribution mean equals `mtbf`."""
    return mtbf / math.gamma(1.0 + 1.0 / shape)


def _pick_failure_type(rng: np.random.Generator) -> str:
    types = list(CORRECTIVE_TAXONOMY.keys())
    probs = np.array(list(CORRECTIVE_TAXONOMY.values()), dtype=float)
    probs /= probs.sum()
    return str(rng.choice(types, p=probs))


def generate(db: Session, months: int = 24, seed: int = 42) -> GenSummary:
    """Populate the database with `months` of synthetic history. Returns a summary
    with the sanity-check figures (Pareto share, counts) used by the exit criteria.

    Caller is responsible for the "refuse if real data exists" guard.
    """
    rng = np.random.default_rng(seed)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    start = now - timedelta(days=int(months * 30.4))

    techs = _ensure_synthetic_users(db, rng)
    profiles = _build_park(db, rng)

    total_corrective = 0
    total_preventive = 0
    failures_per_machine: list[int] = []

    for prof in profiles:
        eq = prof.equipment
        # Walk the timeline drawing Weibull inter-failure gaps. Degrading machines
        # get a gap-shrinking factor that grows toward the present (rising rate).
        t = start + timedelta(days=float(rng.uniform(0, prof.mtbf_days)))
        machine_failures = 0
        while t < now:
            if prof.is_degrading:
                progress = (t - start).total_seconds() / (now - start).total_seconds()
                degrade = 1.0 - 0.65 * progress  # gaps up to 65% shorter by the end
            else:
                degrade = 1.0
            scale = _weibull_scale_for_mtbf(prof.mtbf_days, prof.shape) * degrade
            gap_days = float(scale * rng.weibull(prof.shape))
            gap_days = max(0.25, gap_days)
            t = t + timedelta(days=gap_days)
            if t >= now:
                break
            ftype = _pick_failure_type(rng)
            repair_h = _lognormal_hours(rng, REPAIR_MEDIAN_HOURS.get(ftype, 2.0))
            _add_intervention(db, eq, techs, rng, stop_time=t, failure_type=ftype, repair_hours=repair_h)
            machine_failures += 1
            total_corrective += 1

        # Preventive maintenance roughly monthly, independent of failures.
        pt = start + timedelta(days=float(rng.uniform(0, 30)))
        while pt < now:
            _add_intervention(
                db, eq, techs, rng, stop_time=pt, failure_type="Preventive",
                repair_hours=_lognormal_hours(rng, 1.0),
            )
            total_preventive += 1
            pt = pt + timedelta(days=float(rng.uniform(25, 35)))

        failures_per_machine.append(machine_failures)

    db.commit()

    # Pareto sanity check: share of failures from the top 20% of machines.
    fs = sorted(failures_per_machine, reverse=True)
    top20 = max(1, round(len(fs) * 0.2))
    total_f = sum(fs) or 1
    pareto_share = sum(fs[:top20]) / total_f

    warnings: list[str] = []
    if total_corrective < 3000:
        warnings.append(f"Only {total_corrective} corrective interventions (<3000 target).")
    if pareto_share < 0.6:
        warnings.append(f"Pareto share {pareto_share:.0%} weaker than the ~80% target.")

    return GenSummary(
        machines=len(profiles),
        interventions=total_corrective + total_preventive,
        corrective=total_corrective,
        preventive=total_preventive,
        problem_machines=sum(1 for p in profiles if p.is_problem),
        degrading_machines=sum(1 for p in profiles if p.is_degrading),
        pareto_top20_share=round(pareto_share, 3),
        months=months,
        seed=seed,
        span_start=start.date().isoformat(),
        span_end=now.date().isoformat(),
        warnings=warnings,
    )


def _add_intervention(
    db: Session,
    eq: Equipment,
    techs: list[User],
    rng: np.random.Generator,
    *,
    stop_time: datetime,
    failure_type: str,
    repair_hours: float,
) -> None:
    """Insert one finished intervention + a single work segment (real hands-on
    time = the segment duration, exactly like a live repair)."""
    # Small dispatch delay before the technician starts, then hands-on repair.
    start_time = stop_time + timedelta(minutes=float(rng.uniform(2, 30)))
    end_time = start_time + timedelta(hours=repair_hours)
    tech = techs[int(rng.integers(0, len(techs)))]
    iso = stop_time.isocalendar()

    is_preventive = failure_type == "Preventive"
    iv = Intervention(
        equipment_id=eq.id,
        technician_id=tech.id,
        active_technician_id=None,
        cw=iso.week,
        date=stop_time.date(),
        stop_time=stop_time,
        start_time=start_time,
        end_time=end_time,
        kind=InterventionKind.preventive if is_preventive else InterventionKind.corrective,
        status=InterventionStatus.finished,
        problem_description=f"Synthetic {failure_type.lower()} fault",
        action_taken="Synthetic corrective action" if failure_type != "Preventive" else "Scheduled maintenance",
        failure_type=failure_type,
    )
    db.add(iv)
    db.flush()
    db.add(
        InterventionSegment(
            intervention_id=iv.id,
            technician_id=tech.id,
            started_at=start_time,
            ended_at=end_time,
        )
    )
