# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Query-count guards: endpoints must not issue one query per row (N+1).

Why this file exists
--------------------
On the review deployment the dashboard took 10.9 s to load. `/api/kpi/summary`
alone took 9.49 s, while `/api/kpi/pareto` returned the *same* 69 interventions
from the *same* query helper in 995 ms. The difference was one line: `summary`
reads `Intervention.repair_time_seconds`, which walks the lazy `segments`
relationship, so SQLAlchemy fired one extra SELECT per intervention —
8,495 ms / 69 rows ≈ 123 ms each, exactly one round trip to a database hosted
on another continent.

Timing can't be asserted in CI, but the cause can: an N+1 shows up as a query
count that grows with the number of rows. These tests pin the count instead, so
the regression is caught on a laptop against SQLite where it is invisible to
the naked eye.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import event

from app.models import (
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
from app.security import create_access_token, hash_password


@pytest.fixture()
def admin_headers(db_session) -> dict:
    admin = User(
        full_name="Admin",
        email="admin@test.com",
        password_hash=hash_password("secret1"),
        role=UserRole.admin,
    )
    db_session.add(admin)
    db_session.commit()
    return {"Authorization": f"Bearer {create_access_token(admin.id, admin.role.value)}"}


class _QueryCounter:
    """Counts SQL statements issued on a session's engine inside a `with` block."""

    def __init__(self, session):
        self.engine = session.get_bind()
        self.count = 0
        self.statements: list[str] = []

    def _on_execute(self, conn, cursor, statement, params, context, executemany):
        self.count += 1
        self.statements.append(statement.split("\n")[0][:90])

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self._on_execute)
        return self

    def __exit__(self, *exc):
        event.remove(self.engine, "before_cursor_execute", self._on_execute)
        return False


def _plant(db, n_interventions: int, *, with_segments: bool = True) -> None:
    """A project/line/machine plus `n` finished interventions, each with a segment."""
    project = Project(name="VW270")
    db.add(project)
    db.flush()
    line = Line(name="Line 1", project_id=project.id)
    db.add(line)
    db.flush()
    machine = Equipment(name="CRIMPMATIC 07", line_id=line.id, n_shift=3, h_shift=7.67)
    tech = User(
        full_name="Tech One",
        email="t1@test.com",
        password_hash=hash_password("secret1"),
        role=UserRole.technician,
    )
    db.add_all([machine, tech])
    db.flush()

    base = datetime(2025, 3, 3, 8, 0, tzinfo=timezone.utc)
    for i in range(n_interventions):
        stop = base + timedelta(days=i % 20, hours=i % 5)
        end = stop + timedelta(hours=1)
        iv = Intervention(
            equipment_id=machine.id,
            technician_id=tech.id,
            cw=stop.isocalendar().week,
            date=stop.date(),
            stop_time=stop,
            start_time=stop,
            end_time=end,
            status=InterventionStatus.finished,
            failure_type="Mechanical",
            kind=InterventionKind.corrective,
            problem_description="p",
            action_taken="a",
        )
        db.add(iv)
        db.flush()
        if with_segments:
            db.add(
                InterventionSegment(
                    intervention_id=iv.id, technician_id=tech.id, started_at=stop, ended_at=end
                )
            )
    db.commit()


PERIOD = "date_from=2025-03-01&date_to=2025-03-31"


def _summary_queries(client, db_session, headers, n: int) -> int:
    _plant(db_session, n)
    with _QueryCounter(db_session) as counter:
        res = client.get(f"/api/kpi/summary?{PERIOD}&group_by=equipment", headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()[0]["interventions"] == n
    return counter.count


def test_summary_query_count_does_not_grow_with_interventions(client, db_session, admin_headers):
    """3 interventions and 30 must cost the SAME number of queries.

    Before the fix this was 3 → ~7 queries and 30 → ~34: one SELECT per row on
    `intervention_segments`. That is the bug that cost 8.5 s in production.
    """
    few = _summary_queries(client, db_session, admin_headers, 3)

    # Wipe and refill with 10x the rows, same period.
    db_session.query(InterventionSegment).delete()
    db_session.query(Intervention).delete()
    db_session.query(Equipment).delete()
    db_session.query(Line).delete()
    db_session.query(Project).delete()
    db_session.query(User).filter(User.email == "t1@test.com").delete()
    db_session.commit()

    many = _summary_queries(client, db_session, admin_headers, 30)

    assert many == few, (
        f"/api/kpi/summary issued {few} queries for 3 interventions but {many} for 30 — "
        "the query count must not scale with rows (N+1 regression, see this file's docstring)"
    )


def test_summary_repair_time_still_correct_with_eager_loading(client, db_session, admin_headers):
    """Eager loading must not change the arithmetic — 1 h segments → MTTR 60 min."""
    _plant(db_session, 4)
    res = client.get(f"/api/kpi/summary?{PERIOD}&group_by=equipment", headers=admin_headers)
    assert res.status_code == 200
    row = res.json()[0]
    assert row["interventions"] == 4
    assert row["mttr_minutes"] == pytest.approx(60.0, abs=0.1)


def test_summary_falls_back_to_envelope_without_segments(client, db_session, admin_headers):
    """Imported history has no segments: repair time falls back to end − start."""
    _plant(db_session, 3, with_segments=False)
    res = client.get(f"/api/kpi/summary?{PERIOD}&group_by=equipment", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()[0]["mttr_minutes"] == pytest.approx(60.0, abs=0.1)


def test_pareto_does_not_pay_for_segments_it_never_reads(client, db_session, admin_headers):
    """/pareto reads only timestamps, so it must issue FEWER queries than /summary."""
    _plant(db_session, 20)
    with _QueryCounter(db_session) as pareto:
        assert client.get(f"/api/kpi/pareto?{PERIOD}", headers=admin_headers).status_code == 200
    with _QueryCounter(db_session) as summary:
        assert client.get(f"/api/kpi/summary?{PERIOD}", headers=admin_headers).status_code == 200
    assert pareto.count < summary.count, (
        "the with_segments flag has stopped being selective — /pareto is loading "
        "segments it never reads"
    )


def test_machine_risk_detail_query_count_does_not_grow(client, db_session, admin_headers):
    """The risk-detail modal hung on "Loading…" forever because of this path.

    /api/predictions/machine/{id} reads repair_time_seconds over 50 rows of
    failure history AND calls load_failures_by_machine(db) unfiltered, which
    walks the entire corrective corpus. Both were lazy-loading segments, so
    opening one modal cost one round trip per intervention in the database.
    """
    _plant(db_session, 40)
    machine = db_session.query(Equipment).one()

    with _QueryCounter(db_session) as counter:
        res = client.get(f"/api/predictions/machine/{machine.id}", headers=admin_headers)
    assert res.status_code == 200, res.text
    assert counter.count < 20, (
        f"/api/predictions/machine/{{id}} issued {counter.count} queries for 40 interventions "
        f"— segments are being lazy-loaded again: {counter.statements}"
    )


def test_profile_stats_query_count_does_not_grow(client, db_session):
    """Same N+1 lived in /api/profile/stats (it also reads repair_time_seconds)."""
    _plant(db_session, 25)
    tech = db_session.query(User).filter(User.email == "t1@test.com").one()
    headers = {"Authorization": f"Bearer {create_access_token(tech.id, tech.role.value)}"}

    with _QueryCounter(db_session) as counter:
        res = client.get("/api/profile/stats", headers=headers)
    assert res.status_code == 200, res.text
    assert counter.count < 15, (
        f"/api/profile/stats issued {counter.count} queries for 25 interventions: "
        f"{counter.statements}"
    )
