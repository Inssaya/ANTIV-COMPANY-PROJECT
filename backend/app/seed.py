# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Idempotent startup seed: creates the initial admin user if no admin exists.

Also seeds test data: 2 projects, 2 lines per project, 5 equipment per line,
2 technicians, 1500 interventions, and failure type categories.

Run automatically by the container entrypoint after migrations:
    python -m app.seed
Credentials come from ADMIN_EMAIL / ADMIN_PASSWORD / ADMIN_FULL_NAME env vars.
"""
from datetime import datetime, timedelta, timezone
from random import Random

from sqlalchemy import select

from .config import get_settings
from .database import SessionLocal
from .models import (
    Equipment,
    FailureType,
    Intervention,
    InterventionKind,
    InterventionSegment,
    InterventionStatus,
    Line,
    Project,
    User,
    UserRole,
)
from .security import hash_password


def _seed_test_data(db, rng: Random) -> None:
    """Create test data if no test projects exist."""
    existing_project = db.scalar(select(Project).where(Project.name.in_(["Plant-A", "Plant-B"])).limit(1))
    if existing_project is not None:
        print("Seed: test data already exists, skipping.")
        return

    print("Seed: creating test data (2 projects, 4 lines, 20 equipment, 2 technicians, 1500 interventions)...")

    # Failure types
    failure_types = [
        "Electrical fault",
        "Hydraulic failure",
        "Mechanical wear",
        "Motor bearing",
        "Seal failure",
        "Vibration anomaly",
        "Temperature issue",
        "Preventive maintenance",
    ]
    for ft_name in failure_types:
        if db.scalar(select(FailureType).where(FailureType.name == ft_name)):
            continue
        db.add(FailureType(name=ft_name, is_active=True))
    db.flush()

    # Technicians
    tech1 = User(
        full_name="Ahmed Belkaid",
        email="ahmed@aptiv.local",
        matricule="T001",
        password_hash=hash_password("Tech123456!"),
        role=UserRole.technician,
        is_active=True,
    )
    tech2 = User(
        full_name="Fatima Aziz",
        email="fatima@aptiv.local",
        matricule="T002",
        password_hash=hash_password("Tech123456!"),
        role=UserRole.technician,
        is_active=True,
    )
    db.add_all([tech1, tech2])
    db.flush()

    # Projects
    proj_a = Project(name="Plant-A")
    proj_b = Project(name="Plant-B")
    db.add_all([proj_a, proj_b])
    db.flush()

    # Lines & Equipment
    all_equipment = []
    for proj_idx, proj in enumerate([proj_a, proj_b], start=1):
        for line_idx in range(1, 3):  # 2 lines per project
            line = Line(name=f"Line-{proj_idx}.{line_idx}", project_id=proj.id)
            db.add(line)
            db.flush()

            for eq_idx in range(1, 6):  # 5 equipment per line
                eq = Equipment(
                    name=f"Motor-{proj_idx}.{line_idx}.{eq_idx}",
                    line_id=line.id,
                    serial_no=f"SN-{proj_idx}{line_idx}{eq_idx:02d}",
                    manufacturer="Siemens" if eq_idx % 2 == 0 else "ABB",
                    model="NG-2400" if eq_idx % 2 == 0 else "IRB-1500",
                    n_shift=2,
                    h_shift=8.0,
                    is_active=True,
                )
                db.add(eq)
                db.flush()
                all_equipment.append(eq)

    db.commit()

    # Interventions (1500 total)
    base_date = datetime(2026, 1, 1, tzinfo=timezone.utc)
    techs = [tech1, tech2]
    interventions_per_eq = 1500 // len(all_equipment)

    print(f"  Creating ~{interventions_per_eq} interventions per equipment...")
    batch_size = 100
    batch = []

    for eq_idx, eq in enumerate(all_equipment):
        for int_idx in range(interventions_per_eq + (1 if eq_idx < (1500 % len(all_equipment)) else 0)):
            # Spread interventions over ~6 months
            days_offset = rng.randint(0, 180)
            hours_offset = rng.randint(0, 23)
            stop_time = base_date + timedelta(days=days_offset, hours=hours_offset)

            # ISO week (simplified: days / 7)
            cw = ((stop_time.timetuple().tm_yday - 1) // 7) + 1

            # Finished or in_progress
            is_finished = rng.random() < 0.85
            status = InterventionStatus.finished if is_finished else InterventionStatus.in_progress

            # Duration: 10 min to 8 hours
            duration_minutes = rng.choices(
                [30, 60, 120, 240, 480],
                weights=[20, 30, 25, 15, 10],
            )[0]

            start_time = stop_time + timedelta(minutes=5)  # 5 min after stop
            end_time = (stop_time + timedelta(minutes=duration_minutes)) if is_finished else None

            kind = InterventionKind.corrective if rng.random() < 0.75 else InterventionKind.preventive
            tech_opener = rng.choice(techs)
            tech_active = tech_opener if is_finished or rng.random() < 0.6 else rng.choice(techs)

            intervention = Intervention(
                equipment_id=eq.id,
                technician_id=tech_opener.id,
                active_technician_id=tech_active.id if status == InterventionStatus.in_progress else None,
                cw=cw,
                date=stop_time.date(),
                stop_time=stop_time,
                start_time=start_time,
                end_time=end_time,
                status=status,
                kind=kind,
                failure_type=rng.choice(failure_types),
                problem_description=f"Equipment anomaly detected. Code: {rng.randint(100, 999)}. Status: {'Critical' if rng.random() < 0.1 else 'Normal'}.",
                action_taken="Replaced bearing and lubricant." if rng.random() < 0.5 else "Adjusted alignment and verified operation.",
            )
            batch.append(intervention)

            if len(batch) >= batch_size:
                db.add_all(batch)
                db.commit()
                batch = []

    if batch:
        db.add_all(batch)
        db.commit()

    print(f"Seed: created {len(all_equipment)} equipment, {len(techs)} technicians, ~1500 interventions.")


def seed() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        # Admin user
        existing_admin = db.scalar(select(User).where(User.role == UserRole.admin).limit(1))
        if existing_admin is None:
            db.add(
                User(
                    full_name=settings.admin_full_name,
                    email=settings.admin_email,
                    password_hash=hash_password(settings.admin_password),
                    role=UserRole.admin,
                    is_active=True,
                )
            )
            db.commit()
            print(f"Seed: created initial admin user {settings.admin_email!r}.")
        else:
            print("Seed: admin user already exists.")

        # Demo data — never on a real plant instance (SEED_TEST_DATA=true to opt in).
        if settings.seed_test_data:
            _seed_test_data(db, Random(42))  # deterministic
        else:
            print("Seed: test data disabled (set SEED_TEST_DATA=true to enable).")


if __name__ == "__main__":
    seed()
