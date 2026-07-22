"""Predictive Maintenance API tests: admin guard, generate → recompute → list →
detail flow, explainability (every score has factors), config, and backtest."""
import pytest

from app.models import User, UserRole
from app.security import create_access_token, hash_password


@pytest.fixture()
def admin(db_session) -> User:
    user = User(
        full_name="Admin One",
        email="admin@test.com",
        password_hash=hash_password("secret1"),
        role=UserRole.admin,
    )
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture()
def admin_headers(admin) -> dict:
    return {"Authorization": f"Bearer {create_access_token(admin.id, admin.role.value)}"}


def test_predictions_require_admin(client, auth_headers):
    # A technician (auth_headers fixture) is not allowed near the module.
    assert client.get("/api/predictions", headers=auth_headers).status_code == 403


def test_empty_state_returns_zeroes(client, admin_headers):
    res = client.get("/api/predictions", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 0
    assert body["predictions"] == []


def _seed_synthetic(client, admin_headers, months=12):
    res = client.post(
        "/api/predictions/generate-synthetic",
        json={"months": months, "seed": 42, "force": True},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_generate_then_recompute_then_list(client, admin_headers):
    summary = _seed_synthetic(client, admin_headers)
    assert 40 <= summary["machines"] <= 60

    # Recompute scores.
    rec = client.post("/api/predictions/recompute", json={}, headers=admin_headers)
    assert rec.status_code == 200, rec.text
    rbody = rec.json()
    assert rbody["machines_scored"] == summary["machines"]
    assert rbody["red"] + rbody["orange"] + rbody["green"] == summary["machines"]

    # Ranked list.
    res = client.get("/api/predictions", headers=admin_headers)
    body = res.json()
    assert body["total"] == summary["machines"]
    scores = [p["score"] for p in body["predictions"]]
    assert scores == sorted(scores, reverse=True)  # highest risk first
    for p in body["predictions"]:
        assert 0.0 <= p["score"] <= 1.0
        assert p["risk_level"] in ("red", "orange", "green")
        # FR-07 / NFR-04: no score is ever shown without its factors.
        assert len(p["top_factors"]) >= 1


def test_generate_refuses_without_force_when_data_exists(client, admin_headers):
    _seed_synthetic(client, admin_headers, months=6)
    res = client.post(
        "/api/predictions/generate-synthetic",
        json={"months": 6, "seed": 1, "force": False},
        headers=admin_headers,
    )
    assert res.status_code == 409


def test_machine_detail_has_factors_and_history(client, admin_headers):
    _seed_synthetic(client, admin_headers)
    client.post("/api/predictions/recompute", json={}, headers=admin_headers)
    top = client.get("/api/predictions", headers=admin_headers).json()["predictions"][0]

    res = client.get(f"/api/predictions/machine/{top['equipment_id']}", headers=admin_headers)
    assert res.status_code == 200, res.text
    detail = res.json()
    assert detail["equipment_id"] == top["equipment_id"]
    assert len(detail["top_factors"]) >= 1
    assert len(detail["failure_history"]) >= 1
    assert 0.0 <= detail["score"] <= 1.0


def test_config_update_and_validation(client, admin_headers):
    # Default config exists.
    cfg = client.get("/api/predictions/config", headers=admin_headers).json()
    assert cfg["horizon_days"] == 7

    # Valid update.
    ok = client.put(
        "/api/predictions/config",
        json={"red_threshold": 0.7, "orange_threshold": 0.3, "horizon_days": 14},
        headers=admin_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["horizon_days"] == 14

    # orange must be below red.
    bad = client.put(
        "/api/predictions/config",
        json={"red_threshold": 0.3, "orange_threshold": 0.7, "horizon_days": 7},
        headers=admin_headers,
    )
    assert bad.status_code == 422


def test_preventive_interventions_are_not_failures(client, admin, db_session, machine):
    """A preventive intervention must NOT count as a failure in the risk engine."""
    from datetime import datetime, timezone

    from app.models import Intervention, InterventionKind, InterventionStatus
    from app.predictive.engine import load_failures_by_machine

    now = datetime.now(timezone.utc)
    # One corrective + one preventive on the same machine.
    db_session.add(
        Intervention(
            equipment_id=machine.id, technician_id=admin.id, cw=1, date=now.date(),
            stop_time=now, start_time=now, end_time=now,
            status=InterventionStatus.finished, failure_type="Mechanical",
            kind=InterventionKind.corrective,
        )
    )
    db_session.add(
        Intervention(
            equipment_id=machine.id, technician_id=admin.id, cw=1, date=now.date(),
            stop_time=now, start_time=now, end_time=now,
            status=InterventionStatus.finished, failure_type="Preventive",
            kind=InterventionKind.preventive,
        )
    )
    db_session.commit()

    failures = load_failures_by_machine(db_session, [machine.id]).get(machine.id, [])
    # Only the corrective one is a failure.
    assert len(failures) == 1
    assert failures[0].failure_type == "Mechanical"


def test_manual_entry_defaults_to_corrective(client, admin, admin_headers, machine):
    from datetime import datetime, timedelta, timezone

    stop = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    started = (datetime.now(timezone.utc) - timedelta(hours=1, minutes=50)).isoformat()
    ended = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    res = client.post(
        "/api/interventions/manual",
        json={
            "equipment_id": machine.id,
            "stop_time": stop,
            "technicians": [{"technician_id": admin.id, "started_at": started, "ended_at": ended}],
            "failure_type": "Mechanical",
            # kind omitted → should default to corrective
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "corrective"


def test_manual_entry_accepts_preventive(client, admin, admin_headers, machine):
    from datetime import datetime, timedelta, timezone

    stop = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    started = (datetime.now(timezone.utc) - timedelta(hours=1, minutes=50)).isoformat()
    ended = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    res = client.post(
        "/api/interventions/manual",
        json={
            "equipment_id": machine.id,
            "stop_time": stop,
            "technicians": [{"technician_id": admin.id, "started_at": started, "ended_at": ended}],
            # kind is INDEPENDENT of the failure category: a preventive job can
            # still carry a category like "Other" for grouping.
            "failure_type": "Other",
            "kind": "preventive",
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "preventive"


def test_backtest_reports_lift(client, admin_headers):
    _seed_synthetic(client, admin_headers, months=24)
    res = client.post("/api/predictions/backtest", json={}, headers=admin_headers)
    assert res.status_code == 200, res.text
    report = res.json()
    assert report["n_cases"] > 0
    assert report["lift"] >= 0
    assert isinstance(report["meets_target"], bool)
    assert len(report["folds"]) >= 1
