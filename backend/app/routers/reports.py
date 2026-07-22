"""AI weekly reports (admin-only): list, read, generate/regenerate, delete.

Reports are normally produced by the Monday scheduler job; the generate
endpoint exists for the first run and for regenerating a specific week after
a data correction or import.
"""
import json
from datetime import date, datetime

from pydantic import BaseModel

from ..ai.report import generate_report
from ..deps import AdminUser, DbSession
from ..models import AiReport

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

router = APIRouter(prefix="/api/reports", tags=["reports"])


class ReportSummary(BaseModel):
    id: int
    year: int
    cw: int
    period_start: date
    period_end: date
    status: str
    model: str
    created_at: datetime


class ReportOut(ReportSummary):
    data: dict
    narrative: dict


class GenerateRequest(BaseModel):
    year: int | None = None
    cw: int | None = None  # both empty = the week that just ended


def _summary(r: AiReport) -> ReportSummary:
    return ReportSummary(
        id=r.id, year=r.year, cw=r.cw, period_start=r.period_start, period_end=r.period_end,
        status=r.status, model=r.model, created_at=r.created_at,
    )


def _full(r: AiReport) -> ReportOut:
    return ReportOut(
        **_summary(r).model_dump(),
        data=json.loads(r.data or "{}"),
        narrative=json.loads(r.narrative or "{}"),
    )


@router.get("", response_model=list[ReportSummary])
def list_reports(_: AdminUser, db: DbSession, limit: int = 30) -> list[ReportSummary]:
    rows = db.scalars(
        select(AiReport).order_by(AiReport.year.desc(), AiReport.cw.desc()).limit(min(limit, 100))
    )
    return [_summary(r) for r in rows]


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: int, _: AdminUser, db: DbSession) -> ReportOut:
    r = db.get(AiReport, report_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    return _full(r)


@router.post("/generate", response_model=ReportOut)
def generate(payload: GenerateRequest, admin: AdminUser, db: DbSession) -> ReportOut:
    if (payload.year is None) != (payload.cw is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Provide both year and cw, or neither")
    if payload.cw is not None and not (1 <= payload.cw <= 53):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "cw must be 1-53")
    r = generate_report(db, year=payload.year, cw=payload.cw, user_id=admin.id)
    return _full(r)


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(report_id: int, _: AdminUser, db: DbSession) -> None:
    r = db.get(AiReport, report_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    db.delete(r)
    db.commit()
