# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Synthetic-data generator tests (Phase 1 exit criteria):
seeded/reproducible, correct schema, visible Pareto & failure structure."""
from app.models import Equipment, Intervention, InterventionSegment, InterventionStatus
from app.predictive.generator import generate, has_any_data


def test_generator_populates_production_schema(db_session):
    summary = generate(db_session, months=12, seed=7)
    # Machine park in the specified range.
    assert 40 <= summary.machines <= 60
    assert db_session.query(Equipment).count() == summary.machines
    # A healthy volume of interventions with a substantial corrective share.
    # (Over a short window with reliable machines, ~monthly preventive events can
    # outnumber breakdowns — so we assert volume, not corrective > preventive.)
    assert summary.interventions > 500
    assert summary.corrective > 200
    assert db_session.query(Intervention).count() == summary.interventions
    # Every corrective intervention is finished and has a work segment (so repair
    # time = Σ segments works exactly as for a live repair).
    assert db_session.query(InterventionSegment).count() >= summary.corrective
    assert (
        db_session.query(Intervention).filter(Intervention.status == InterventionStatus.finished).count()
        == summary.interventions
    )


def test_generator_is_reproducible(db_session):
    a = generate(db_session, months=6, seed=123)
    # A second DB with the same seed must produce identical headline figures.
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.database import Base

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session2 = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        b = generate(session2, months=6, seed=123)
        assert a.machines == b.machines
        assert a.interventions == b.interventions
        assert a.corrective == b.corrective
        assert a.pareto_top20_share == b.pareto_top20_share
    finally:
        session2.close()
        engine.dispose()


def test_generator_produces_pareto_structure(db_session):
    summary = generate(db_session, months=24, seed=42)
    # ~20% of machines should account for a disproportionate share of failures.
    assert summary.pareto_top20_share > 0.35
    assert summary.problem_machines >= 1
    assert summary.degrading_machines >= 1


def test_has_any_data_guard(db_session):
    assert has_any_data(db_session) is False
    generate(db_session, months=3, seed=1)
    assert has_any_data(db_session) is True
