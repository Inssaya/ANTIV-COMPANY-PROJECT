# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Excel exports (openpyxl): raw interventions and the KPI report."""
import io
from datetime import date as date_type, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font

from ..config import get_settings
from ..deps import AdminUser, DbSession
from .data import record_operation
from .interventions import list_interventions
from .kpi import kpi_summary

router = APIRouter(prefix="/api/export", tags=["export"])

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _workbook_response(wb: Workbook, filename: str) -> StreamingResponse:
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _local(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.astimezone(ZoneInfo(get_settings().local_timezone)).strftime("%Y-%m-%d %H:%M")


def _qty(q: float) -> str:
    """Drop the trailing .0 on whole quantities (2.0 → '2', 1.5 → '1.5')."""
    return str(int(q)) if float(q).is_integer() else str(q)


@router.get("/interventions.xlsx")
def export_interventions(
    admin: AdminUser,
    db: DbSession,
    technician_id: int | None = None,
    equipment_id: int | None = None,
    line_id: int | None = None,
    project_id: int | None = None,
    cw: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> StreamingResponse:
    rows = list_interventions(
        user=admin,
        db=db,
        technician_id=technician_id,
        equipment_id=equipment_id,
        line_id=line_id,
        project_id=project_id,
        cw=cw,
        date_from=date_from,
        date_to=date_to,
        status_filter=None,
        limit=2000,
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "Interventions"
    headers = [
        "ID", "CW", "Date", "Project", "Line", "Equipment", "Technician (opened by)",
        "Stop time", "Start repair", "End repair",
        "Downtime (min)", "Repair time (min)", "Pause (min)", "Technicians involved",
        "Status", "Kind", "Failure type", "Problem", "Action", "Spare parts",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for r in rows:
        techs = sorted({s.technician_name for s in r.segments if s.technician_name}) or [r.technician_name]
        parts = "; ".join(f"{p.part_name} ×{_qty(p.quantity)}" for p in r.parts)
        ws.append([
            r.id, r.cw, r.date.isoformat(), r.project_name, r.line_name, r.equipment_name, r.technician_name,
            _local(r.stop_time), _local(r.start_time), _local(r.end_time),
            round(r.downtime_seconds / 60, 1) if r.downtime_seconds is not None else None,
            round(r.repair_time_seconds / 60, 1) if r.repair_time_seconds is not None else None,
            round(r.pause_seconds / 60, 1) if r.pause_seconds else 0,
            ", ".join(techs),
            r.status.value, r.kind.value, r.failure_type, r.problem_description, r.action_taken, parts,
        ])
    record_operation(
        db, action="export", category="interventions", filename="interventions.xlsx",
        summary=f"{len(rows)} interventions exported", user_id=admin.id,
    )
    return _workbook_response(wb, "interventions.xlsx")


@router.get("/kpi.xlsx")
def export_kpi(
    admin: AdminUser,
    db: DbSession,
    group_by: str = "line",
    year: int | None = None,
    cw: int | None = None,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    project_id: int | None = None,
    line_id: int | None = None,
) -> StreamingResponse:
    rows = kpi_summary(
        _=admin,
        db=db,
        group_by=group_by,
        year=year,
        cw=cw,
        date_from=date_from,
        date_to=date_to,
        project_id=project_id,
        line_id=line_id,
        equipment_id=None,
    )

    wb = Workbook()
    ws = wb.active
    ws.title = f"KPI per {group_by}"
    headers = [
        group_by.capitalize(), "Interventions", "Planned hours",
        "MTTR (min)", "MTBF (h)", "Availability (%)", "Downtime (h)", "Downtime rate (%)",
        "Availability target", "MTTR target (min)", "MTBF target (h)", "Downtime rate target (%)",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        ws.append([
            r.scope_name, r.interventions, r.operating_hours,
            r.mttr_minutes, r.mtbf_hours, r.availability_pct, r.downtime_hours, r.downtime_rate_pct,
            r.availability_target, r.mttr_target_minutes, r.mtbf_target_hours, r.downtime_rate_target,
        ])
    record_operation(
        db, action="export", category="kpi", filename="kpi-report.xlsx",
        summary=f"KPI report per {group_by} ({len(rows)} rows)", user_id=admin.id,
    )
    return _workbook_response(wb, "kpi-report.xlsx")
