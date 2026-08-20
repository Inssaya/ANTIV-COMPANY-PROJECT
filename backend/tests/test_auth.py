# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Auth + RBAC: login flow, bad credentials, technician vs admin permissions."""


def test_login_and_me(client, technician):
    res = client.post("/api/auth/login", json={"email": "tech@test.com", "password": "secret1"})
    assert res.status_code == 200
    token = res.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "tech@test.com"


def test_login_wrong_password(client, technician):
    res = client.post("/api/auth/login", json={"email": "tech@test.com", "password": "wrong"})
    assert res.status_code == 401


def test_technician_cannot_manage_users_or_catalogue(client, auth_headers):
    assert client.get("/api/users", headers=auth_headers).status_code == 403
    assert (
        client.post("/api/catalogue/projects", json={"name": "X"}, headers=auth_headers).status_code == 403
    )


def test_anonymous_is_rejected(client):
    assert client.get("/api/profile/stats").status_code == 401
