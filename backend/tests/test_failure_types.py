# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Failure-type management: admin CRUD, rename cascade, no hard delete once used."""
import pytest

from app.models import User, UserRole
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


def _record_intervention(client, auth_headers, machine, failure_type="Mechanical"):
    from datetime import datetime, timedelta, timezone

    res = client.post(
        "/api/interventions/start",
        json={
            "equipment_id": machine.id,
            "stop_time": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "failure_type": failure_type,
        },
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    iv = res.json()
    client.post(f"/api/interventions/{iv['id']}/finish", json={}, headers=auth_headers)
    return iv


def test_technician_dropdown_lists_only_active_types(client, auth_headers, admin_headers):
    types = client.get("/api/failure-types", headers=admin_headers).json()
    mechanical = next(t for t in types if t["name"] == "Mechanical")
    client.patch(f"/api/failure-types/{mechanical['id']}", json={"is_active": False}, headers=admin_headers)

    names = client.get("/api/interventions/failure-types", headers=auth_headers).json()
    assert "Mechanical" not in names
    assert "Electrical" in names


def test_admin_can_create_and_technician_can_use_new_type(client, auth_headers, admin_headers, machine):
    res = client.post("/api/failure-types", json={"name": "Hydraulic"}, headers=admin_headers)
    assert res.status_code == 201
    iv = _record_intervention(client, auth_headers, machine, failure_type="Hydraulic")
    assert iv["failure_type"] == "Hydraulic"


def test_technician_cannot_manage_failure_types(client, auth_headers):
    assert client.post("/api/failure-types", json={"name": "X"}, headers=auth_headers).status_code == 403


def test_inactive_type_rejected_on_new_interventions(client, auth_headers, admin_headers, machine):
    types = client.get("/api/failure-types", headers=admin_headers).json()
    mechanical = next(t for t in types if t["name"] == "Mechanical")
    client.patch(f"/api/failure-types/{mechanical['id']}", json={"is_active": False}, headers=admin_headers)

    from datetime import datetime, timedelta, timezone

    res = client.post(
        "/api/interventions/start",
        json={
            "equipment_id": machine.id,
            "stop_time": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "failure_type": "Mechanical",
        },
        headers=auth_headers,
    )
    assert res.status_code == 422


def test_rename_cascades_to_existing_interventions(client, auth_headers, admin_headers, machine):
    iv = _record_intervention(client, auth_headers, machine, failure_type="Mechanical")

    types = client.get("/api/failure-types", headers=admin_headers).json()
    mechanical = next(t for t in types if t["name"] == "Mechanical")
    res = client.patch(f"/api/failure-types/{mechanical['id']}", json={"name": "Mechanic"}, headers=admin_headers)
    assert res.status_code == 200

    history = client.get("/api/interventions", headers=auth_headers).json()
    assert next(h for h in history if h["id"] == iv["id"])["failure_type"] == "Mechanic"


def test_used_type_is_deactivated_not_deleted(client, auth_headers, admin_headers, machine):
    _record_intervention(client, auth_headers, machine, failure_type="Electrical")

    types = client.get("/api/failure-types", headers=admin_headers).json()
    electrical = next(t for t in types if t["name"] == "Electrical")
    res = client.delete(f"/api/failure-types/{electrical['id']}", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["is_active"] is False  # deactivated, kept for history

    # An unused type CAN be hard-deleted.
    created = client.post("/api/failure-types", json={"name": "Temporary"}, headers=admin_headers).json()
    res = client.delete(f"/api/failure-types/{created['id']}", headers=admin_headers)
    assert res.status_code == 200 and res.json() is None
    remaining = {t["name"] for t in client.get("/api/failure-types?include_inactive=true", headers=admin_headers).json()}
    assert "Temporary" not in remaining and "Electrical" in remaining
