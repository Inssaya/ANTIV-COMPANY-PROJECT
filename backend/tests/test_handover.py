# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Shift hand-over: segments, per-technician repair time, pause time, takeover,
waiting list, and spare-parts persistence.

Repair time = Σ segment durations (excludes hand-over pauses).
Downtime = end - stop (one continuous breakdown → one failure for MTBF).
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.models import User, UserRole
from app.security import create_access_token, hash_password


def _stop_time(minutes_ago: int = 30) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()


@pytest.fixture()
def technician2(db_session) -> User:
    user = User(
        full_name="Tech Two",
        email="tech2@test.com",
        password_hash=hash_password("secret2"),
        role=UserRole.technician,
    )
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture()
def auth2(technician2) -> dict:
    return {"Authorization": f"Bearer {create_access_token(technician2.id, technician2.role.value)}"}


def _start(client, headers, machine, **overrides):
    payload = {
        "equipment_id": machine.id,
        "stop_time": _stop_time(),
        "problem_description": "belt broken",
        "failure_type": "Mechanical",
        **overrides,
    }
    return client.post("/api/interventions/start", json=payload, headers=headers)


def test_handover_then_takeover_by_another_technician(client, auth_headers, auth2, machine):
    iv = _start(client, auth_headers, machine).json()

    # Tech 1 hands it over.
    res = client.post(f"/api/interventions/{iv['id']}/handover", json={}, headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "in_progress"
    assert body["active_technician_id"] is None
    assert body["waiting_takeover"] is True

    # It now appears in the waiting list (any technician can see it).
    waiting = client.get("/api/interventions/waiting", headers=auth2).json()
    assert [w["id"] for w in waiting] == [iv["id"]]

    # Tech 1 is now free to start another repair (segment closed).
    assert _start(client, auth_headers, machine).status_code == 201

    # Tech 2 takes it over.
    res = client.post(f"/api/interventions/{iv['id']}/takeover", json={}, headers=auth2)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["active_technician_id"] is not None
    assert body["waiting_takeover"] is False
    assert len(body["segments"]) == 2

    # Tech 2 finishes it.
    res = client.post(f"/api/interventions/{iv['id']}/finish", json={"action_taken": "done"}, headers=auth2)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "finished"
    # Two segments, both closed → repair time counted from both.
    assert len([s for s in body["segments"] if s["ended_at"]]) == 2
    assert body["repair_time_seconds"] is not None and body["repair_time_seconds"] >= 0
    # Downtime spans the whole breakdown (from stop_time to finish).
    assert body["downtime_seconds"] > body["repair_time_seconds"]


def test_pause_time_is_the_gap_between_technicians(client, auth_headers, auth2, machine, db_session):
    from app.models import Intervention, InterventionSegment

    iv = _start(client, auth_headers, machine).json()
    client.post(f"/api/interventions/{iv['id']}/handover", json={}, headers=auth_headers)
    client.post(f"/api/interventions/{iv['id']}/takeover", json={}, headers=auth2)

    # Force a measurable gap: first segment ended 10 min before the second began.
    segs = (
        db_session.query(InterventionSegment)
        .filter(InterventionSegment.intervention_id == iv["id"])
        .order_by(InterventionSegment.started_at)
        .all()
    )
    base = datetime.now(timezone.utc) - timedelta(minutes=20)
    segs[0].started_at = base
    segs[0].ended_at = base + timedelta(minutes=5)          # 5 min of work
    segs[1].started_at = base + timedelta(minutes=15)       # 10 min pause
    db_session.commit()

    res = client.post(f"/api/interventions/{iv['id']}/finish", json={}, headers=auth2)
    body = res.json()
    # Pause ≈ 10 min = 600s (finish closes segment 2 "now" ~ base+20min).
    assert 590 <= body["pause_seconds"] <= 610


def test_cannot_takeover_twice(client, auth_headers, auth2, machine):
    iv = _start(client, auth_headers, machine).json()
    client.post(f"/api/interventions/{iv['id']}/handover", json={}, headers=auth_headers)
    assert client.post(f"/api/interventions/{iv['id']}/takeover", json={}, headers=auth2).status_code == 200
    # Second takeover (by tech 1) now conflicts — someone already holds it.
    assert client.post(f"/api/interventions/{iv['id']}/takeover", json={}, headers=auth_headers).status_code == 409


def test_takeover_blocked_when_technician_has_open_segment(client, auth_headers, auth2, machine):
    # Tech 2 starts their own repair, then tries to take over a waiting one.
    iv = _start(client, auth_headers, machine).json()
    client.post(f"/api/interventions/{iv['id']}/handover", json={}, headers=auth_headers)
    assert _start(client, auth2, machine).status_code == 201  # tech2 now busy
    assert client.post(f"/api/interventions/{iv['id']}/takeover", json={}, headers=auth2).status_code == 409


def test_parts_are_saved_on_finish_and_listed(client, auth_headers, machine):
    iv = _start(client, auth_headers, machine).json()
    res = client.post(
        f"/api/interventions/{iv['id']}/finish",
        json={"action_taken": "swapped", "parts": [
            {"part_name": "Douille de piker", "quantity": 2},
            {"part_name": "Capteur laser", "quantity": 1},
        ]},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    names = {p["part_name"] for p in body["parts"]}
    assert names == {"Douille de piker", "Capteur laser"}
    qty = {p["part_name"]: p["quantity"] for p in body["parts"]}
    assert qty["Douille de piker"] == 2


def test_handover_only_by_the_active_technician(client, auth_headers, auth2, machine):
    iv = _start(client, auth_headers, machine).json()
    # Tech 2 (not the active tech) cannot hand it over.
    assert client.post(f"/api/interventions/{iv['id']}/handover", json={}, headers=auth2).status_code == 403


def _iso(h: int, m: int = 0) -> str:
    """A time today at HH:MM in UTC, in the past."""
    base = (datetime.now(timezone.utc) - timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)
    return base.isoformat()


def test_manual_entry_single_technician(client, auth_headers, technician, machine):
    res = client.post(
        "/api/interventions/manual",
        json={
            "equipment_id": machine.id,
            "stop_time": _iso(8, 0),
            "technicians": [{"technician_id": technician.id, "started_at": _iso(8, 10), "ended_at": _iso(9, 0)}],
            "failure_type": "Mechanical",
            "problem_description": "jam",
            "action_taken": "cleared",
            "parts": [{"part_name": "Fuse", "quantity": 3}],
        },
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "finished"
    assert len(body["segments"]) == 1
    # repair ≈ 50 min, downtime ≈ 60 min (stop 08:00 → end 09:00)
    assert 2900 <= body["repair_time_seconds"] <= 3100
    assert 3500 <= body["downtime_seconds"] <= 3700
    assert body["parts"][0]["part_name"] == "Fuse"


def test_manual_entry_two_technicians_tracks_pause(client, auth_headers, technician, technician2, machine):
    res = client.post(
        "/api/interventions/manual",
        json={
            "equipment_id": machine.id,
            "stop_time": _iso(8, 0),
            "technicians": [
                {"technician_id": technician.id, "started_at": _iso(8, 0), "ended_at": _iso(8, 30)},
                {"technician_id": technician2.id, "started_at": _iso(9, 0), "ended_at": _iso(9, 30)},
            ],
            "failure_type": "Mechanical",
        },
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert len(body["segments"]) == 2
    # repair = 30 + 30 = 60 min; pause = 30 min gap; downtime = 08:00→09:30 = 90 min
    assert 3500 <= body["repair_time_seconds"] <= 3700
    assert 1700 <= body["pause_seconds"] <= 1900
    assert 5300 <= body["downtime_seconds"] <= 5500


def test_manual_entry_rejects_segment_before_stop(client, auth_headers, technician, machine):
    res = client.post(
        "/api/interventions/manual",
        json={
            "equipment_id": machine.id,
            "stop_time": _iso(10, 0),
            "technicians": [{"technician_id": technician.id, "started_at": _iso(9, 0), "ended_at": _iso(9, 30)}],
            "failure_type": "Mechanical",
        },
        headers=auth_headers,
    )
    assert res.status_code == 422


def test_technicians_list_available_to_technician(client, auth_headers, technician):
    res = client.get("/api/interventions/technicians", headers=auth_headers)
    assert res.status_code == 200
    ids = {t["id"] for t in res.json()}
    assert technician.id in ids
