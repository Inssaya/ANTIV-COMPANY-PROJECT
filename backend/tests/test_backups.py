# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""On-demand database backup, and the empty-dump detection.

Context: the nightly backup service was silently producing 20-byte files —
`gzip` of nothing — whenever `pg_dump` failed, because the shell creates the
redirect target before the dump runs. Those files were then listed as ordinary
backups, which is worse than having none: it looks like the data is covered.
"""
import gzip
import os

import pytest

from app.models import User, UserRole
from app.routers import data as data_router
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


@pytest.fixture()
def backup_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(data_router, "BACKUP_DIR", str(tmp_path))
    return tmp_path


def test_empty_dump_is_listed_as_failed_and_not_downloadable(client, admin_headers, backup_dir):
    """A failed pg_dump leaves a valid-but-empty gzip. It must not masquerade
    as a usable backup."""
    good = backup_dir / "maintenance-20260101-000000.sql.gz"
    with gzip.open(good, "wb") as fh:
        fh.write(b"-- a real dump\n" * 200)
    empty = backup_dir / "maintenance-20260102-000000.sql.gz"
    with gzip.open(empty, "wb"):
        pass  # exactly what a failed dump leaves behind

    assert empty.stat().st_size < 100, "sanity: an empty gzip really is tiny"

    res = client.get("/api/data/backups", headers=admin_headers)
    assert res.status_code == 200
    by_name = {b["filename"]: b for b in res.json()}
    assert by_name["maintenance-20260101-000000.sql.gz"]["is_valid"] is True
    assert by_name["maintenance-20260102-000000.sql.gz"]["is_valid"] is False


def test_a_small_but_valid_dump_is_not_mistaken_for_a_failure(client, admin_headers, backup_dir):
    """Judging a dump by its FILE size is wrong, and this is the case that
    proves it: dump text is highly repetitive, so 3 KB of real SQL compresses
    to well under 200 bytes. Only the uncompressed length distinguishes a small
    dump from an empty one."""
    small = backup_dir / "maintenance-20260104-000000.sql.gz"
    with gzip.open(small, "wb") as fh:
        fh.write(b"-- a real dump\n" * 200)  # 3000 bytes in, ~60 bytes on disk

    assert small.stat().st_size < 200, "sanity: it really does compress that far"

    res = client.get("/api/data/backups", headers=admin_headers)
    entry = next(b for b in res.json() if b["filename"] == small.name)
    assert entry["is_valid"] is True


def test_a_file_that_is_not_gzip_is_not_a_backup(client, admin_headers, backup_dir):
    bogus = backup_dir / "maintenance-20260105-000000.sql.gz"
    bogus.write_bytes(b"this is not gzip data, it is a truncated write" * 40)

    res = client.get("/api/data/backups", headers=admin_headers)
    entry = next(b for b in res.json() if b["filename"] == bogus.name)
    assert entry["is_valid"] is False


def test_in_progress_dumps_are_hidden(client, admin_headers, backup_dir):
    """A dump being written must not appear as a finished backup."""
    partial = backup_dir / ".in-progress-20260103-000000.sql.gz"
    partial.write_bytes(b"\x1f\x8b" + b"\x00" * 500)

    res = client.get("/api/data/backups", headers=admin_headers)
    assert res.status_code == 200
    assert res.json() == []


def test_backup_now_reports_clearly_when_it_cannot_run(client, admin_headers, backup_dir):
    """The tests run on SQLite, so pg_dump cannot apply. The endpoint must say
    so plainly instead of failing with a stack trace."""
    res = client.post("/api/data/backups/run", headers=admin_headers)
    assert res.status_code == 503
    detail = res.json()["detail"]
    assert "PostgreSQL" in detail or "pg_dump" in detail
    # Nothing half-written was left behind.
    assert list(backup_dir.iterdir()) == []


def test_backup_endpoints_are_admin_only(client, auth_headers, backup_dir):
    assert client.post("/api/data/backups/run", headers=auth_headers).status_code == 403
    assert client.get("/api/data/backups", headers=auth_headers).status_code == 403
    assert client.get("/api/data/backups/storage", headers=auth_headers).status_code == 403


def test_backup_now_does_not_require_a_mounted_directory(client, admin_headers, monkeypatch, tmp_path):
    """Render and similar hosts have no persistent backup volume — 'Back up
    now' must not be gated on one existing. (It still fails here because the
    tests run on SQLite and pg_dump has nothing Postgres to talk to; the point
    is WHICH error surfaces — never "directory not mounted".)"""
    monkeypatch.setattr(data_router, "BACKUP_DIR", str(tmp_path / "does-not-exist"))
    res = client.post("/api/data/backups/run", headers=admin_headers)
    assert res.status_code == 503
    assert "not mounted" not in res.json()["detail"]
    assert "PostgreSQL" in res.json()["detail"] or "pg_dump" in res.json()["detail"]


def test_storage_status_reports_the_missing_directory_honestly(client, admin_headers, monkeypatch, tmp_path):
    monkeypatch.setattr(data_router, "BACKUP_DIR", str(tmp_path / "does-not-exist"))

    res = client.get("/api/data/backups/storage", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["mounted"] is False
    assert "Back up now" in body["detail"]  # tells the admin the escape hatch

    assert client.get("/api/data/backups", headers=admin_headers).json() == []


def test_storage_status_reports_a_real_mount(client, admin_headers, backup_dir):
    res = client.get("/api/data/backups/storage", headers=admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["mounted"] is True
    assert body["path"] == str(backup_dir)


def test_compose_backup_loop_guards_against_the_empty_dump_bug():
    """The nightly loop must wait for the database, use pipefail, and stage
    through a temp file. Losing any of the three brings the 20-byte files back.
    """
    compose = os.path.join(os.path.dirname(__file__), "..", "..", "docker-compose.yml")
    with open(compose, encoding="utf-8") as fh:
        text = fh.read()

    assert "pg_isready" in text, "must wait for the database before dumping"
    assert "pipefail" in text, "gzip success must not mask a pg_dump failure"
    assert ".in-progress-" in text, "dump to a temp file, move into place on success"
