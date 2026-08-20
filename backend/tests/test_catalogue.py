# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Catalogue: rename project/line, equipment identity fields, unique serial number."""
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


def _line(client, admin_headers) -> int:
    p = client.post("/api/catalogue/projects", json={"name": "P1"}, headers=admin_headers).json()
    l = client.post("/api/catalogue/lines", json={"name": "L1", "project_id": p["id"]}, headers=admin_headers).json()
    return l["id"]


def test_rename_project_and_line(client, admin_headers):
    p = client.post("/api/catalogue/projects", json={"name": "Old"}, headers=admin_headers).json()
    res = client.patch(f"/api/catalogue/projects/{p['id']}", json={"name": "New"}, headers=admin_headers)
    assert res.status_code == 200 and res.json()["name"] == "New"

    l = client.post("/api/catalogue/lines", json={"name": "L-old", "project_id": p["id"]}, headers=admin_headers).json()
    res = client.patch(f"/api/catalogue/lines/{l['id']}", json={"name": "L-new"}, headers=admin_headers)
    assert res.status_code == 200 and res.json()["name"] == "L-new"


def test_equipment_identity_fields_saved(client, admin_headers):
    line_id = _line(client, admin_headers)
    res = client.post(
        "/api/catalogue/equipment",
        json={
            "name": "M1", "line_id": line_id, "n_shift": 3, "h_shift": 7.67,
            "serial_no": "SN-001", "manufacturer": "Komax", "model": "Alpha 488", "notes": "north bay",
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["serial_no"] == "SN-001"
    assert body["manufacturer"] == "Komax"
    assert body["model"] == "Alpha 488"
    assert body["notes"] == "north bay"


def test_serial_number_is_globally_unique(client, admin_headers):
    line_id = _line(client, admin_headers)
    a = client.post(
        "/api/catalogue/equipment",
        json={"name": "A", "line_id": line_id, "n_shift": 1, "h_shift": 8, "serial_no": "DUP"},
        headers=admin_headers,
    )
    assert a.status_code == 201
    b = client.post(
        "/api/catalogue/equipment",
        json={"name": "B", "line_id": line_id, "n_shift": 1, "h_shift": 8, "serial_no": "DUP"},
        headers=admin_headers,
    )
    assert b.status_code == 409


def test_blank_serial_numbers_do_not_collide(client, admin_headers):
    line_id = _line(client, admin_headers)
    for name in ("A", "B"):
        res = client.post(
            "/api/catalogue/equipment",
            json={"name": name, "line_id": line_id, "n_shift": 1, "h_shift": 8, "serial_no": ""},
            headers=admin_headers,
        )
        assert res.status_code == 201, res.text
        assert res.json()["serial_no"] is None
