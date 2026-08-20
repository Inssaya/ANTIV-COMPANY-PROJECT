# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Self-service password reset, email verification, and code-confirmed deactivation.

Email is never actually sent here: `mailer.send_*` is monkeypatched to capture
the message. What matters is the state machine around the code — expiry,
single use, attempt burning, purpose isolation — because that is what makes an
8-digit code safe enough to email.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import mailer
from app.codes import issue_code, verify_code
from app.models import CodePurpose, Equipment, Intervention, InterventionStatus, Line, Project, User, UserRole
from app.security import create_access_token, hash_password, verify_password


@pytest.fixture()
def admin(db_session) -> User:
    user = User(
        full_name="Admin",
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


@pytest.fixture()
def sent(monkeypatch) -> list[dict]:
    """Capture outbound mail instead of sending it.

    Both entry points are patched: the templates go through `send_email`, while
    the reset flow calls `send_email_detailed` so it can report the transport's
    own error text back to the caller.
    """
    captured: list[dict] = []

    def fake_send(to, subject, body):
        captured.append({"to": to, "subject": subject, "body": body})
        return True

    def fake_send_detailed(to, subject, body):
        fake_send(to, subject, body)
        return True, "captured by the test"

    monkeypatch.setattr(mailer, "send_email", fake_send)
    monkeypatch.setattr(mailer, "send_email_detailed", fake_send_detailed)
    monkeypatch.setattr(mailer, "email_configured", lambda: True)
    return captured


def code_from(message: dict) -> str:
    """Pull the 8-digit code out of a message body."""
    import re

    match = re.search(r"\b(\d{8})\b", message["body"])
    assert match, f"no code in: {message['body']}"
    return match.group(1)


# ------------------------------------------------------------ password reset

def test_forgot_password_emails_a_code_and_resets(client, db_session, technician, sent):
    res = client.post("/api/auth/forgot-password", json={"email": technician.email})
    assert res.status_code == 200
    assert len(sent) == 1

    code = code_from(sent[0])
    res = client.post(
        "/api/auth/reset-password",
        json={"email": technician.email, "code": code, "new_password": "brandnew1"},
    )
    assert res.status_code == 204

    db_session.refresh(technician)
    assert verify_password("brandnew1", technician.password_hash)
    # Receiving the mail proves the address works, so it counts as verified.
    assert technician.is_verified is True

    # And the new password actually logs in.
    login = client.post("/api/auth/login", json={"email": technician.email, "password": "brandnew1"})
    assert login.status_code == 200


def test_unknown_email_is_rejected_so_a_typo_is_visible_immediately(client, sent):
    """A vague "if that address exists" answer leaves someone who mistyped their
    address waiting for a code that was never coming. On a tool where one admin
    creates every account for a known team, saying so plainly is the better
    trade."""
    res = client.post("/api/auth/forgot-password", json={"email": "nobody@test.com"})
    assert res.status_code == 404
    assert "No account" in res.json()["detail"]
    assert sent == []


def test_deactivated_account_cannot_reset(client, db_session, technician, sent):
    """Otherwise a removed user could talk their way back in through recovery."""
    technician.is_active = False
    db_session.commit()

    res = client.post("/api/auth/forgot-password", json={"email": technician.email})
    assert res.status_code == 403
    assert sent == []


def test_the_code_only_ever_goes_to_the_address_on_the_account(client, technician, sent):
    """A typo in the CASE of an address still resolves to the same account, and
    the code goes to the stored address — never to whatever was typed."""
    res = client.post("/api/auth/forgot-password", json={"email": technician.email.upper()})
    assert res.status_code == 200
    assert sent[0]["to"] == technician.email          # stored form, not the typed one
    assert "@" in res.json()["detail"]                 # tells the user where it went
    assert technician.email not in res.json()["detail"]  # ...without printing it in full


def test_delivery_failure_is_reported_rather_than_claimed_as_sent(client, technician, monkeypatch):
    """If the transport refuses, saying "code sent" leaves the user retrying
    forever. This is the Render case: outbound SMTP is unroutable."""
    monkeypatch.setattr(mailer, "email_configured", lambda: True)
    monkeypatch.setattr(
        mailer,
        "send_email_detailed",
        lambda to, subject, body: (False, "The server has no route to the SMTP port (errno 101)."),
    )

    res = client.post("/api/auth/forgot-password", json={"email": technician.email})
    assert res.status_code == 502
    assert "errno 101" in res.json()["detail"]


def test_code_is_single_use(client, technician, sent):
    client.post("/api/auth/forgot-password", json={"email": technician.email})
    code = code_from(sent[0])
    body = {"email": technician.email, "code": code, "new_password": "firsttry1"}
    assert client.post("/api/auth/reset-password", json=body).status_code == 204

    body["new_password"] = "secondtry1"
    assert client.post("/api/auth/reset-password", json=body).status_code == 400


def test_wrong_code_is_rejected_and_burns_after_max_attempts(client, db_session, technician, sent):
    from app.config import get_settings

    client.post("/api/auth/forgot-password", json={"email": technician.email})
    real = code_from(sent[0])
    wrong = "00000000" if real != "00000000" else "11111111"

    for _ in range(get_settings().code_max_attempts):
        res = client.post(
            "/api/auth/reset-password",
            json={"email": technician.email, "code": wrong, "new_password": "nope12345"},
        )
        assert res.status_code == 400

    # The budget is exhausted, so even the CORRECT code no longer works.
    res = client.post(
        "/api/auth/reset-password",
        json={"email": technician.email, "code": real, "new_password": "nope12345"},
    )
    assert res.status_code == 400


def test_expired_code_is_rejected(client, db_session, technician, sent):
    from app.models import VerificationCode

    client.post("/api/auth/forgot-password", json={"email": technician.email})
    code = code_from(sent[0])

    record = db_session.scalar(select(VerificationCode).where(VerificationCode.user_id == technician.id))
    record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    res = client.post(
        "/api/auth/reset-password",
        json={"email": technician.email, "code": code, "new_password": "toolate12"},
    )
    assert res.status_code == 400


def test_email_match_is_case_insensitive(client, technician, sent):
    """A capitalised address must reach the same account, or recovery silently
    fails for anyone whose mail client capitalises for them."""
    res = client.post("/api/auth/forgot-password", json={"email": technician.email.upper()})
    assert res.status_code == 200
    assert len(sent) == 1


def test_a_reset_code_cannot_be_replayed_to_deactivate_a_user(db_session, admin, technician):
    """Purpose isolation: one code authorises one kind of action."""
    code, _ = issue_code(db_session, user_id=admin.id, purpose=CodePurpose.password_reset)
    assert not verify_code(
        db_session,
        user_id=admin.id,
        purpose=CodePurpose.user_deactivation,
        code=code,
        target_user_id=technician.id,
    )


# ------------------------------------------------------------- verification

def test_admin_created_user_starts_unverified_and_can_still_log_in(client, admin_headers, sent):
    res = client.post(
        "/api/users",
        json={"full_name": "New Tech", "email": "new@test.com", "role": "technician"},
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["is_verified"] is False
    # The password was generated for the admin, not invented by them.
    assert body["generated_password"] and len(body["generated_password"]) >= 8

    login = client.post(
        "/api/auth/login", json={"email": "new@test.com", "password": body["generated_password"]}
    )
    assert login.status_code == 200, "an unverified account must still be usable"


def test_verify_email_flips_the_flag(client, db_session, technician, sent):
    headers = {"Authorization": f"Bearer {create_access_token(technician.id, technician.role.value)}"}
    res = client.post("/api/auth/request-verification", headers=headers)
    assert res.status_code == 200 and res.json()["sent"] is True

    code = code_from(sent[-1])
    assert client.post("/api/auth/verify-email", json={"code": code}, headers=headers).status_code == 204

    db_session.refresh(technician)
    assert technician.is_verified is True


def test_login_records_last_login(client, db_session, technician):
    assert technician.last_login_at is None
    client.post("/api/auth/login", json={"email": technician.email, "password": "secret1"})
    db_session.refresh(technician)
    assert technician.last_login_at is not None


# -------------------------------------------------- code-confirmed deactivation

def _give_intervention(db, tech: User) -> None:
    project = Project(name="VW270")
    db.add(project)
    db.flush()
    line = Line(name="L1", project_id=project.id)
    db.add(line)
    db.flush()
    machine = Equipment(name="M1", line_id=line.id, n_shift=3, h_shift=7.67)
    db.add(machine)
    db.flush()
    stop = datetime(2025, 3, 3, 8, 0, tzinfo=timezone.utc)
    db.add(
        Intervention(
            equipment_id=machine.id,
            technician_id=tech.id,
            cw=stop.isocalendar().week,
            date=stop.date(),
            stop_time=stop,
            start_time=stop,
            end_time=stop + timedelta(hours=1),
            status=InterventionStatus.finished,
            failure_type="Mechanical",
        )
    )
    db.commit()


def test_deactivating_a_user_with_history_requires_the_emailed_code(
    client, db_session, admin, admin_headers, technician, sent
):
    _give_intervention(db_session, technician)

    # The plain PATCH route refuses, so a stray click cannot do it.
    direct = client.patch(f"/api/users/{technician.id}", json={"is_active": False}, headers=admin_headers)
    assert direct.status_code == 409

    res = client.post(f"/api/users/{technician.id}/request-deactivation-code", headers=admin_headers)
    assert res.status_code == 200
    # The code goes to the ADMIN, not to the person being deactivated.
    assert sent[-1]["to"] == admin.email

    code = code_from(sent[-1])
    res = client.post(
        f"/api/users/{technician.id}/deactivate", json={"code": code}, headers=admin_headers
    )
    assert res.status_code == 200 and res.json()["is_active"] is False

    db_session.refresh(technician)
    assert technician.is_active is False


def test_deactivation_keeps_the_history(client, db_session, admin_headers, technician, sent):
    _give_intervention(db_session, technician)
    before = db_session.query(Intervention).count()

    client.post(f"/api/users/{technician.id}/request-deactivation-code", headers=admin_headers)
    code = code_from(sent[-1])
    client.post(f"/api/users/{technician.id}/deactivate", json={"code": code}, headers=admin_headers)

    assert db_session.query(Intervention).count() == before
    assert db_session.get(User, technician.id) is not None


def test_a_code_for_one_user_cannot_deactivate_another(
    client, db_session, admin_headers, technician, sent
):
    other = User(
        full_name="Other Tech",
        email="other@test.com",
        password_hash=hash_password("secret1"),
        role=UserRole.technician,
    )
    db_session.add(other)
    db_session.commit()

    client.post(f"/api/users/{technician.id}/request-deactivation-code", headers=admin_headers)
    code = code_from(sent[-1])

    res = client.post(f"/api/users/{other.id}/deactivate", json={"code": code}, headers=admin_headers)
    assert res.status_code == 400
    db_session.refresh(other)
    assert other.is_active is True


def test_admin_cannot_deactivate_themselves(client, admin, admin_headers, sent):
    res = client.post(f"/api/users/{admin.id}/request-deactivation-code", headers=admin_headers)
    assert res.status_code == 400


def test_user_without_history_is_deleted_outright(client, db_session, admin_headers, technician):
    res = client.delete(f"/api/users/{technician.id}", headers=admin_headers)
    assert res.status_code == 204
    assert db_session.get(User, technician.id) is None


def test_user_with_history_is_never_deleted(client, db_session, admin_headers, technician):
    _give_intervention(db_session, technician)
    res = client.delete(f"/api/users/{technician.id}", headers=admin_headers)
    assert res.status_code == 409
    assert db_session.get(User, technician.id) is not None


# ------------------------------------------------------------- user detail

def test_detail_gives_analysis_for_a_technician(client, db_session, admin_headers, technician):
    _give_intervention(db_session, technician)
    res = client.get(f"/api/users/{technician.id}/detail", headers=admin_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["has_analysis"] is True
    assert body["interventions_total"] == 1
    assert body["interventions_finished"] == 1
    assert body["machines_worked"] == 1
    assert body["mttr_seconds"] == pytest.approx(3600, abs=1)
    assert body["user"]["is_verified"] is False


def test_detail_has_no_analysis_for_an_admin(client, admin, admin_headers):
    res = client.get(f"/api/users/{admin.id}/detail", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["has_analysis"] is False
    assert body["recent"] == []


def test_detail_is_admin_only(client, auth_headers, technician):
    res = client.get(f"/api/users/{technician.id}/detail", headers=auth_headers)
    assert res.status_code == 403
