"""Data operations trace + backups listing (the "Files" section).

We keep a dated, categorized record of every import/export instead of storing
the files themselves — the app stays lean. Database backups are produced nightly
by the `backup` compose service into ./backups (mounted read-only here) and are
listed/downloaded from disk.
"""
import os
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import AdminUser, DbSession
from ..models import DataOperation
from ..schemas import BackupFileOut, DataOperationOut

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


@router.get("/backups", response_model=list[BackupFileOut])
def list_backups(_: AdminUser) -> list[BackupFileOut]:
    if not os.path.isdir(BACKUP_DIR):
        return []
    out: list[BackupFileOut] = []
    for name in os.listdir(BACKUP_DIR):
        path = os.path.join(BACKUP_DIR, name)
        if not os.path.isfile(path):
            continue
        st = os.stat(path)
        out.append(
            BackupFileOut(
                filename=name,
                size_bytes=st.st_size,
                created_at=datetime.fromtimestamp(st.st_mtime, tz=timezone.utc),
            )
        )
    out.sort(key=lambda b: b.created_at, reverse=True)
    return out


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
