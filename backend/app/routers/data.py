# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Data operations trace + backups listing (the "Files" section).

We keep a dated, categorized record of every import/export instead of storing
the files themselves — the app stays lean. Database backups are produced nightly
by the `backup` compose service into ./backups (mounted read-only here) and are
listed/downloaded from disk.
"""
import gzip
import os
import shutil
import subprocess
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from .. import mailer
from ..config import get_settings
from ..deps import AdminUser, DbSession
from ..models import DataOperation
from ..schemas import BackupFileOut, BackupStorageOut, DataOperationOut, EmailStatusOut, EmailTestRequest

router = APIRouter(prefix="/api/data", tags=["data"])

BACKUP_DIR = os.environ.get("BACKUP_DIR", "/backups")


def record_operation(
    db: Session, *, action: str, category: str, filename: str, summary: str, user_id: int | None
) -> None:
    """Append one row to the import/export trace. Best-effort: never blocks the
    actual operation if logging fails."""
    try:
        db.add(
            DataOperation(action=action, category=category, filename=filename, summary=summary, user_id=user_id)
        )
        db.commit()
    except Exception:
        db.rollback()


@router.get("/operations", response_model=list[DataOperationOut])
def list_operations(
    _: AdminUser,
    db: DbSession,
    action: str | None = None,
    category: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 200,
) -> list[DataOperationOut]:
    query = select(DataOperation).order_by(DataOperation.created_at.desc())
    if action:
        query = query.where(DataOperation.action == action)
    if category:
        query = query.where(DataOperation.category == category)
    if date_from:
        query = query.where(DataOperation.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        query = query.where(DataOperation.created_at <= datetime.fromisoformat(date_to + "T23:59:59"))
    rows = list(db.scalars(query.limit(min(limit, 500))))
    return [
        DataOperationOut(
            id=r.id,
            action=r.action,
            category=r.category,
            filename=r.filename,
            summary=r.summary,
            user_name=r.user.full_name if r.user else None,
            created_at=r.created_at,
        )
        for r in rows
    ]


# A dump is judged by its UNCOMPRESSED size, not its file size.
#
# The obvious check — "is the file tiny?" — is wrong: dump text is extremely
# repetitive, so a small but perfectly valid dump can compress below any
# threshold you pick, and would be reported as failed. Gzip records the
# uncompressed length in the last four bytes of the stream, so the real size is
# one seek away regardless of how well it compressed.
MIN_DUMP_BYTES = 512


def _uncompressed_size(path: str) -> int | None:
    """Uncompressed length from the gzip trailer, or None if unreadable.

    ISIZE is modulo 2**32; irrelevant here, where dumps are measured in
    hundreds of kilobytes, but it is why this is not a general-purpose helper.
    """
    try:
        with open(path, "rb") as fh:
            if fh.read(2) != b"\x1f\x8b":
                return None  # not a gzip file at all
            fh.seek(-4, os.SEEK_END)
            return int.from_bytes(fh.read(4), "little")
    except OSError:
        return None


def _is_usable_dump(path: str) -> bool:
    size = _uncompressed_size(path)
    if size is None:
        return False
    return size >= MIN_DUMP_BYTES


@router.get("/backups", response_model=list[BackupFileOut])
def list_backups(_: AdminUser) -> list[BackupFileOut]:
    if not os.path.isdir(BACKUP_DIR):
        return []
    out: list[BackupFileOut] = []
    for name in os.listdir(BACKUP_DIR):
        path = os.path.join(BACKUP_DIR, name)
        if not os.path.isfile(path):
            continue
        if name.startswith(".in-progress-"):
            continue  # a dump being written right now
        st = os.stat(path)
        out.append(
            BackupFileOut(
                filename=name,
                size_bytes=st.st_size,
                created_at=datetime.fromtimestamp(st.st_mtime, tz=timezone.utc),
                is_valid=_is_usable_dump(path),
            )
        )
    out.sort(key=lambda b: b.created_at, reverse=True)
    return out


@router.get("/email-status", response_model=EmailStatusOut)
def email_status(_: AdminUser) -> EmailStatusOut:
    """What the mail transport is, and whether it is usable — without sending.

    Exists because the alternative way to test email in production is to trigger
    a real password reset and watch the server log, which needs shell access.
    """
    return EmailStatusOut(
        provider=(get_settings().email_provider or "smtp").strip().lower(),
        configured=mailer.email_configured(),
        detail=mailer.configuration_hint(),
    )


@router.post("/email-test", response_model=EmailStatusOut)
def email_test(admin: AdminUser, payload: EmailTestRequest) -> EmailStatusOut:
    """Send one test message to the acting admin and report exactly what happened.

    Reports the transport's own error text, because that is what names the real
    cause — an unverified sender, a rejected key, a blocked port.
    """
    to = (payload.to or admin.email).strip()
    ok, detail = mailer.send_email_detailed(
        to,
        "Test message from the maintenance platform",
        "This is a test message.\n\n"
        "If you are reading it, outbound email is working and password-reset\n"
        "and verification codes will reach their recipients.\n",
    )
    return EmailStatusOut(
        provider=(get_settings().email_provider or "smtp").strip().lower(),
        configured=mailer.email_configured(),
        sent=ok,
        detail=detail,
    )


def _run_pg_dump() -> bytes:
    """Run pg_dump against the configured database and gzip the result.

    Raises HTTPException on any failure, with a message naming the actual
    cause (missing pg_dump, non-Postgres database, pg_dump's own stderr).
    """
    if shutil.which("pg_dump") is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "pg_dump is not installed in this container, so on-demand backups are unavailable.",
        )
    url = make_url(get_settings().database_url)
    if not url.get_backend_name().startswith("postgresql"):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "On-demand backup requires PostgreSQL.")

    env = {**os.environ, "PGPASSWORD": url.password or ""}
    command = [
        "pg_dump",
        "-h", url.host or "db",
        "-p", str(url.port or 5432),
        "-U", url.username or "postgres",
        url.database or "postgres",
    ]
    try:
        process = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    except Exception as exc:  # noqa: BLE001 — surface any failure as one message
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Backup failed: {exc}")
    if process.returncode != 0:
        detail = (process.stderr or b"").decode("utf-8", "replace")[:400] or "pg_dump failed"
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Backup failed: {detail}")
    return gzip.compress(process.stdout)


@router.get("/backups/storage", response_model=BackupStorageOut)
def backup_storage(_: AdminUser) -> BackupStorageOut:
    """Whether there is anywhere durable to keep a backup on this host.

    A platform like Render runs only the single web-service process from the
    Dockerfile — it does not run docker-compose's separate nightly `backup`
    service, and its local disk is not persistent across deploys. `mounted =
    False` there is the correct, expected answer, not a fault to fix by
    "choosing a folder": whatever got written to that disk would vanish on the
    next deploy anyway.
    """
    if os.path.isdir(BACKUP_DIR):
        return BackupStorageOut(
            mounted=True,
            path=BACKUP_DIR,
            detail=f"Nightly backups are kept in {BACKUP_DIR} and listed below.",
        )
    return BackupStorageOut(
        mounted=False,
        path=BACKUP_DIR,
        detail=(
            "No persistent storage is mounted on this deployment, so there is no nightly "
            "backup history to show. “Back up now” still works — it downloads straight "
            "to your browser instead of being kept on the server."
        ),
    )


@router.post("/backups/run")
def run_backup(admin: AdminUser, db: DbSession) -> Response:
    """Take a database dump right now and send it straight to the browser.

    Deliberately does NOT depend on BACKUP_DIR being mounted. The nightly
    backup writes to disk because nobody is present to catch a download at
    2 a.m.; an admin pressing this button IS present, so the dump is simply
    streamed as a file — an ordinary PostgreSQL dump, restorable with psql, not
    a format that needs this application to read back.

    A platform like Render runs only this single web-service process — it does
    not run docker-compose's separate nightly `backup` service, and its local
    disk is not persistent across deploys. Writing "the backup" to a directory
    there would silently vanish on the next deploy, which is a worse failure
    mode than never having written it (see the empty-dump fix this file
    already carries). Streaming sidesteps that class of bug entirely: nothing
    is trusted to survive on the server, the admin holds the file the moment
    it is made.

    When BACKUP_DIR *is* a real mounted volume (the on-premise / docker-compose
    deployment), the dump is ALSO saved there, best-effort, so it shows up
    alongside the nightly dumps in the list below — but a failure to persist
    never blocks the download the admin is waiting on.
    """
    raw = _run_pg_dump()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    filename = f"maintenance-{stamp}.sql.gz"

    persisted = False
    if os.path.isdir(BACKUP_DIR):
        tmp_path = os.path.join(BACKUP_DIR, f".in-progress-{stamp}.sql.gz")
        final_path = os.path.join(BACKUP_DIR, filename)
        try:
            with open(tmp_path, "wb") as fh:
                fh.write(raw)
            os.replace(tmp_path, final_path)
            persisted = True
        except OSError:
            # Best-effort only — the browser download below is what the admin
            # actually asked for, and it does not depend on this succeeding.
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    record_operation(
        db,
        action="export",
        category="backup",
        filename=filename,
        summary=f"Manual database backup ({len(raw) // 1024} KB)"
        + ("" if persisted else " — downloaded only, no persistent storage on this host"),
        user_id=admin.id,
    )
    return Response(
        content=raw,
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _safe_backup_path(filename: str) -> str:
    # Guard against path traversal — only a bare filename inside BACKUP_DIR.
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid filename")
    path = os.path.join(BACKUP_DIR, filename)
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Backup not found")
    return path


@router.get("/backups/{filename}")
def download_backup(filename: str, _: AdminUser) -> FileResponse:
    return FileResponse(_safe_backup_path(filename), filename=filename, media_type="application/gzip")


@router.delete("/backups/{filename}", status_code=status.HTTP_204_NO_CONTENT)
def delete_backup(filename: str, _: AdminUser) -> Response:
    os.remove(_safe_backup_path(filename))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/operations/{op_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_operation(op_id: int, _: AdminUser, db: DbSession) -> Response:
    op = db.get(DataOperation, op_id)
    if op is not None:
        db.delete(op)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/operations", status_code=status.HTTP_204_NO_CONTENT)
def clear_operations(_: AdminUser, db: DbSession, action: str | None = None) -> Response:
    """Clear the whole import/export trace (optionally just one action)."""
    from sqlalchemy import delete as sa_delete

    stmt = sa_delete(DataOperation)
    if action:
        stmt = stmt.where(DataOperation.action == action)
    db.execute(stmt)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
