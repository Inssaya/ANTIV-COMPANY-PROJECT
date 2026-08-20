# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Chronometer state-transition tests: start → in_progress (server timestamp),
single in_progress per technician, resume-on-load, finish → finished."""
from datetime import datetime, timedelta, timezone


def _stop_time() -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()


def _start(client, auth_headers, machine, **overrides):
    payload = {
        "equipment_id": machine.id,
        "stop_time": _stop_time(),
        "problem_description": "belt broken",
        "failure_type": "Mechanical",
        **overrides,
    }
    return client.post("/api/interventions/start", json=payload, headers=auth_headers)


def test_start_persists_server_start_time_and_status(client, auth_headers, machine):
    res = _start(client, auth_headers, machine)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "in_progress"
    assert body["start_time"] is not None  # server-side timestamp, not client-provided
    assert body["end_time"] is None
    # start_time is "now", within a small tolerance. (Compare tz-naively: the
    # SQLite test DB drops the offset that PostgreSQL keeps.)
    started = datetime.fromisoformat(body["start_time"]).replace(tzinfo=None)
    assert abs((datetime.now(timezone.utc).replace(tzinfo=None) - started).total_seconds()) < 5


def test_only_one_in_progress_per_technician(client, auth_headers, machine):
    assert _start(client, auth_headers, machine).status_code == 201
    second = _start(client, auth_headers, machine)
    assert second.status_code == 409


def test_resume_on_load_returns_the_open_intervention(client, auth_headers, machine):
    started = _start(client, auth_headers, machine).json()
    res = client.get("/api/interventions/me/in-progress", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert body is not None and body["id"] == started["id"]

    # Chronometer resumes from the stored start_time. (Compare as naive datetimes:
    # the SQLite test DB drops the timezone suffix that PostgreSQL keeps.)
    def naive(ts: str) -> datetime:
        return datetime.fromisoformat(ts).replace(tzinfo=None)

    assert naive(body["start_time"]) == naive(started["start_time"])


def test_finish_sets_end_time_and_frees_the_technician(client, auth_headers, machine):
    iv = _start(client, auth_headers, machine).json()

    res = client.post(
        f"/api/interventions/{iv['id']}/finish",
        json={"action_taken": "replaced belt", "failure_type": "Mechanical"},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "finished"
    assert body["end_time"] is not None
    assert body["repair_time_seconds"] is not None and body["repair_time_seconds"] >= 0
    # downtime = end - stop (~10 min of downtime from the stop_time fixture)
    assert body["downtime_seconds"] is not None and body["downtime_seconds"] > 0

    # Cannot finish twice
    assert (
        client.post(f"/api/interventions/{iv['id']}/finish", json={}, headers=auth_headers).status_code == 409
    )

    # No in-progress intervention anymore → next start is allowed
    assert client.get("/api/interventions/me/in-progress", headers=auth_headers).json() is None
    assert _start(client, auth_headers, machine).status_code == 201


def test_start_rejects_future_stop_time(client, auth_headers, machine):
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    res = _start(client, auth_headers, machine, stop_time=future)
    assert res.status_code == 422


def test_start_rejects_unknown_failure_type(client, auth_headers, machine):
    res = _start(client, auth_headers, machine, failure_type="Gremlins")
    assert res.status_code == 422


def test_correction_writes_audit_trail(client, auth_headers, machine):
    iv = _start(client, auth_headers, machine).json()
    client.post(f"/api/interventions/{iv['id']}/finish", json={}, headers=auth_headers)

    res = client.patch(
        f"/api/interventions/{iv['id']}",
        json={"problem_description": "corrected description", "failure_type": "Electrical"},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text

    audit = client.get(f"/api/interventions/{iv['id']}/audit", headers=auth_headers).json()
    changed_fields = {a["field_changed"] for a in audit}
    assert changed_fields == {"problem_description", "failure_type"}
    by_field = {a["field_changed"]: a for a in audit}
    assert by_field["failure_type"]["old_value"] == "Mechanical"
    assert by_field["failure_type"]["new_value"] == "Electrical"
