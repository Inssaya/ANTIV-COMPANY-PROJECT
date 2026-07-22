"""Admin bulk-import (CSV catalogue, or the site's Excel KPI workbook) + test-data wipe.

CSV (equipment catalogue only), header required:

    project,line,equipment,n_shift,h_shift
    VW270,Line 1,CRIMPMATIC 07,3,7.67

Excel workbook (.xlsx) — the maintenance KPI template used on site. One upload imports:

1. The EQUIPEMENTS sheet (Équipement, PROJECT, N.SHIFT, H.SHIFT). The Excel has
   no line level, so each equipment gets a line with the same name.
2. The GLOBAL sheet (interventions history: Date, CW, Équipement, PROJECT, Type,
   Heure l'arrêt, Heure début, Heure fin, Description De Problem, Action,
   Technicien). Rows are validated one by one; bad rows are reported and skipped
   without blocking the rest:
   - date + equipment required; times parsed from cells or "HH:MM" strings
   - only finished repairs are imported (needs an end time)
   - stop time falls back to the repair start when missing (as in GLOBAL)
   - overnight repairs (end before start) roll to the next day
   - downtime must stay within 24h, repair time can't be negative
   - technicians are matched by matricule and auto-created when unknown
   - unknown failure types are added to the failure-types table
   - duplicates (same equipment + same stop instant) are skipped

- Missing projects/lines/equipment are created on the fly.
"""
import csv
import io
import secrets
from datetime import date as date_type
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import openpyxl
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import delete, select, text, update

from ..config import get_settings
from ..deps import AdminUser, DbSession
from ..models import (
    DataOperation,
    Equipment,
    FailureType,
    Intervention,
    InterventionAudit,
    InterventionKind,
    InterventionPart,
    InterventionSegment,
    InterventionStatus,
    KpiTarget,
    Line,
    Project,
    User,
    UserRole,
)
from ..security import hash_password
from .data import record_operation

router = APIRouter(prefix="/api/import", tags=["import"])

REQUIRED_COLUMNS = {"project", "line", "equipment", "n_shift", "h_shift"}
MAX_SIZE = 10 * 1024 * 1024
MAX_REPORTED_ERRORS = 40

# Header aliases in the Excel template (lowercased, stripped).
H_EQUIPMENT = {"équipement", "equipement", "equipment"}
H_PROJECT = {"project", "projet"}
H_NSHIFT = {"n.shift", "n_shift", "nshift"}
H_HSHIFT = {"h.shift", "h_shift", "hshift"}
H_DATE = {"date"}
H_CW = {"cw"}
H_TYPE = {"type"}
H_STOP = {"heure l'arrêt", "heure l'arret", "heure arrêt", "heure arret"}
H_START = {"heure début", "heure debut"}
H_END = {"heure fin"}
H_TECH = {"technicien", "technician"}
H_PROBLEM_PREFIX = "description"
H_ACTION = {"action"}
H_PART = {"pieces de rechange", "pièces de rechange", "piece de rechange", "spare parts", "parts"}
H_QTY = {"qty", "quantity", "quantité", "quantite"}


class ImportReport(BaseModel):
    created: int
    skipped_duplicates: int
    errors: list[str]


class WorkbookReport(BaseModel):
    equipment: ImportReport
    interventions: ImportReport


class WipeReport(BaseModel):
    interventions: int
    equipment: int
    lines: int
    projects: int
    targets: int
    users: int
    failure_types: int


def _cap_errors(errors: list[str]) -> list[str]:
    if len(errors) > MAX_REPORTED_ERRORS:
        hidden = len(errors) - MAX_REPORTED_ERRORS
        return errors[:MAX_REPORTED_ERRORS] + [f"… and {hidden} more rows with problems"]
    return errors


class _Catalogue:
    """Caches projects/lines/equipment and creates missing ones (line = equipment name for Excel)."""

    def __init__(self, db: DbSession):
        self.db = db
        self.projects = {p.name: p for p in db.scalars(select(Project))}
        all_lines = list(db.scalars(select(Line)))
        self.lines = {(l.project_id, l.name): l for l in all_lines}
        lines_by_id = {l.id: l for l in all_lines}
        self.equipment = {
            (lines_by_id[e.line_id].project_id, e.name): e for e in db.scalars(select(Equipment))
        }

    def project(self, name: str) -> Project:
        p = self.projects.get(name)
        if p is None:
            p = Project(name=name)
            self.db.add(p)
            self.db.flush()
            self.projects[name] = p
        return p

    def line(self, project: Project, name: str) -> Line:
        l = self.lines.get((project.id, name))
        if l is None:
            l = Line(name=name, project_id=project.id)
            self.db.add(l)
            self.db.flush()
            self.lines[(project.id, name)] = l
        return l

    def get_or_create_equipment(
        self, project_name: str, line_name: str, equipment_name: str, n_shift: int = 3, h_shift: float = 7.67
    ) -> tuple[Equipment, bool]:
        """Returns (equipment, created)."""
        project = self.project(project_name)
        key = (project.id, equipment_name)
        eq = self.equipment.get(key)
        if eq is not None:
            return eq, False
        line = self.line(project, line_name)
        eq = Equipment(name=equipment_name, line_id=line.id, n_shift=n_shift, h_shift=round(h_shift, 2))
        self.db.add(eq)
        self.db.flush()
        self.equipment[key] = eq
        return eq, True


def _import_equipment_rows(db: DbSession, cat: _Catalogue, rows: list[tuple[int, str, str, str, str, str]]) -> ImportReport:
    created = 0
    skipped = 0
    errors: list[str] = []

    for row_num, project_name, line_name, equipment_name, n_shift_raw, h_shift_raw in rows:
        if not project_name or not line_name or not equipment_name:
            errors.append(f"Row {row_num}: project, line and equipment are all required")
            continue
        try:
            n_shift = int(float(n_shift_raw))
            h_shift = float(h_shift_raw.replace(",", "."))
        except ValueError:
            errors.append(f"Row {row_num}: n_shift must be an integer and h_shift a number")
            continue
        if not (1 <= n_shift <= 10) or not (0 < h_shift <= 24):
            errors.append(f"Row {row_num}: n_shift must be 1-10 and h_shift 0-24")
            continue

        _, was_created = cat.get_or_create_equipment(project_name, line_name, equipment_name, n_shift, h_shift)
        if was_created:
            created += 1
        else:
            skipped += 1

    return ImportReport(created=created, skipped_duplicates=skipped, errors=_cap_errors(errors))


# ---------- Cell parsing helpers ----------

# Formula results that mean "no value" (filler rows below the real data).
EXCEL_ERRORS = {"#N/A", "#REF!", "#VALUE!", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!"}


def _cell_str(row: tuple, i: int | None) -> str:
    if i is None or i >= len(row) or row[i] is None:
        return ""
    s = str(row[i]).strip()
    return "" if s in EXCEL_ERRORS else s


def _as_date(v) -> date_type | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date_type):
        return v
    if isinstance(v, str):
        s = v.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                pass
    return None


def _as_time(v) -> time | None:
    if isinstance(v, datetime):
        return v.time()
    if isinstance(v, time):
        return v
    if isinstance(v, str):
        s = v.strip()
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                return datetime.strptime(s, fmt).time()
            except ValueError:
                pass
    return None


def _header_map(ws) -> dict[str, int]:
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None) or ()
    cols: dict[str, int] = {}
    for i, c in enumerate(header):
        if c is None:
            continue
        name = str(c).strip().lower()
        if name:
            cols.setdefault(name, i)

    def find(aliases: set[str]) -> int | None:
        return next((idx for name, idx in cols.items() if name in aliases), None)

    mapped = {
        "equipment": find(H_EQUIPMENT),
        "project": find(H_PROJECT),
        "n_shift": find(H_NSHIFT),
        "h_shift": find(H_HSHIFT),
        "date": find(H_DATE),
        "cw": find(H_CW),
        "type": find(H_TYPE),
        "stop": find(H_STOP),
        "start": find(H_START),
        "end": find(H_END),
        "tech": find(H_TECH),
        "action": find(H_ACTION),
        "part": find(H_PART),
        "qty": find(H_QTY),
        "problem": next((idx for name, idx in cols.items() if name.startswith(H_PROBLEM_PREFIX)), None),
    }
    return {k: v for k, v in mapped.items() if v is not None}


def _find_equipment_sheet(wb):
    for ws in wb.worksheets:
        m = _header_map(ws)
        if {"equipment", "project", "n_shift", "h_shift"} <= m.keys():
            return ws, m
    return None, {}


def _find_interventions_sheet(wb):
    # Prefer the sheet literally named GLOBAL (full history); otherwise first sheet
    # that has the interventions-log columns.
    ordered = sorted(wb.worksheets, key=lambda ws: ws.title.strip().upper() != "GLOBAL")
    for ws in ordered:
        m = _header_map(ws)
        if {"equipment", "date", "start", "end"} <= m.keys():
            return ws, m
    return None, {}


class _TechDirectory:
    """Users by matricule; auto-creates technician accounts for unknown badges."""

    def __init__(self, db: DbSession):
        self.db = db
        self.by_matricule = {u.matricule: u for u in db.scalars(select(User)) if u.matricule}
        self.fallback: User | None = db.scalar(select(User).where(User.email == "import@local"))
        self.created = 0

    def _normalize(self, raw: str) -> str:
        # Excel often gives "548.0" for numeric cells.
        s = raw.strip()
        if s.endswith(".0"):
            s = s[:-2]
        return s[:30]

    def resolve(self, raw: str) -> User:
        m = self._normalize(raw)
        if not m:
            if self.fallback is None:
                self.fallback = User(
                    full_name="Imported (no technician)",
                    email="import@local",
                    password_hash=hash_password(secrets.token_hex(16)),
                    role=UserRole.technician,
                    is_active=False,
                )
                self.db.add(self.fallback)
                self.db.flush()
            return self.fallback
        user = self.by_matricule.get(m)
        if user is None:
            user = User(
                full_name=f"Tech {m}",
                matricule=m,
                email=f"tech{m.lower().replace(' ', '')}@local",
                password_hash=hash_password(secrets.token_hex(16)),
                role=UserRole.technician,
                is_active=True,
            )
            self.db.add(user)
            self.db.flush()
            self.by_matricule[m] = user
            self.created += 1
        return user


def _import_interventions(db: DbSession, cat: _Catalogue, ws, col: dict[str, int]) -> ImportReport:
    tz = ZoneInfo(get_settings().local_timezone)
    techs = _TechDirectory(db)

    failure_types = {ft.name for ft in db.scalars(select(FailureType))}
    existing = {
        (eq_id, stop.astimezone(ZoneInfo("UTC")))
        for eq_id, stop in db.execute(select(Intervention.equipment_id, Intervention.stop_time))
    }

    created = 0
    skipped = 0
    errors: list[str] = []

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        equipment_name = _cell_str(row, col.get("equipment"))
        project_name = _cell_str(row, col.get("project"))
        raw_date = row[col["date"]] if col.get("date") is not None and col["date"] < len(row) else None

        day = _as_date(raw_date)
        # No date AND no equipment → filler/formula row below the data; ignore silently.
        if day is None and not equipment_name:
            continue
        if day is None:
            errors.append(f"Row {row_num}: missing or unreadable date")
            continue
        if not equipment_name:
            errors.append(f"Row {row_num}: missing equipment name")
            continue
        if not project_name:
            errors.append(f"Row {row_num}: missing project for '{equipment_name}'")
            continue

        start_t = _as_time(row[col["start"]] if col.get("start") is not None and col["start"] < len(row) else None)
        end_t = _as_time(row[col["end"]] if col.get("end") is not None and col["end"] < len(row) else None)
        stop_t = _as_time(row[col["stop"]] if col.get("stop") is not None and col["stop"] < len(row) else None)

        if end_t is None:
            errors.append(f"Row {row_num}: no end time — only finished repairs are imported")
            continue
        if start_t is None:
            start_t = stop_t  # repair start unknown → assume it began at the stop
        if start_t is None:
            errors.append(f"Row {row_num}: neither stop nor start time present")
            continue
        if stop_t is None:
            stop_t = start_t  # GLOBAL sheet often has no stop column filled

        stop_dt = datetime.combine(day, stop_t, tzinfo=tz)
        start_dt = datetime.combine(day, start_t, tzinfo=tz)
        end_dt = datetime.combine(day, end_t, tzinfo=tz)
        if start_dt < stop_dt:  # repair started after midnight
            start_dt += timedelta(days=1)
        if end_dt < start_dt:  # repair finished after midnight
            end_dt += timedelta(days=1)

        downtime_h = (end_dt - stop_dt).total_seconds() / 3600
        if not (0 < downtime_h <= 24):
            errors.append(f"Row {row_num}: downtime of {downtime_h:.1f}h is outside the accepted 0-24h range")
            continue

        equipment, _ = cat.get_or_create_equipment(project_name, equipment_name, equipment_name)

        key = (equipment.id, stop_dt.astimezone(ZoneInfo("UTC")))
        if key in existing:
            skipped += 1
            continue
        existing.add(key)

        failure = _cell_str(row, col.get("type"))[:60] or "Other"
        if failure not in failure_types:
            db.add(FailureType(name=failure, is_active=True))
            db.flush()
            failure_types.add(failure)

        cw_raw = _cell_str(row, col.get("cw"))
        try:
            cw = int(float(cw_raw))
            if not (1 <= cw <= 53):
                raise ValueError
        except ValueError:
            cw = day.isocalendar().week

        intervention = Intervention(
            equipment_id=equipment.id,
            technician_id=techs.resolve(_cell_str(row, col.get("tech"))).id,
            cw=cw,
            date=day,
            stop_time=stop_dt,
            start_time=start_dt,
            end_time=end_dt,
            status=InterventionStatus.finished,
            problem_description=_cell_str(row, col.get("problem")),
            action_taken=_cell_str(row, col.get("action")),
            failure_type=failure,
            # Legacy Excel has no explicit kind column: derive it from the old
            # convention (failure_type 'Preventive' = planned work, else breakdown).
            kind=InterventionKind.preventive if failure == "Preventive" else InterventionKind.corrective,
        )
        db.add(intervention)

        # Spare part(s) used (PIECES DE RECHANGE / QTY) — optional columns.
        part_name = _cell_str(row, col.get("part"))
        if part_name:
            qty_raw = _cell_str(row, col.get("qty"))
            try:
                qty = float(qty_raw.replace(",", ".")) if qty_raw else 1.0
                if qty <= 0:
                    qty = 1.0
            except ValueError:
                qty = 1.0
            db.flush()  # need intervention.id
            db.add(InterventionPart(intervention_id=intervention.id, part_name=part_name[:160], quantity=qty))
        created += 1

    if techs.created:
        # Prepend so the note survives the error cap.
        errors.insert(
            0,
            f"ℹ {techs.created} technician account(s) auto-created from matricules — set their names/passwords in Users",
        )
    return ImportReport(created=created, skipped_duplicates=skipped, errors=_cap_errors(errors))


# ---------- Endpoints ----------

@router.post("/equipment", response_model=ImportReport)
async def import_equipment_csv(admin: AdminUser, db: DbSession, file: UploadFile = File(...)) -> ImportReport:
    raw = await file.read()
    if len(raw) > MAX_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "CSV larger than 10 MB")
    try:
        text_data = raw.decode("utf-8-sig")  # tolerate Excel's BOM
    except UnicodeDecodeError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "File must be UTF-8 encoded CSV")

    reader = csv.DictReader(io.StringIO(text_data))
    if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset({c.strip().lower() for c in reader.fieldnames}):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"CSV header must contain: {', '.join(sorted(REQUIRED_COLUMNS))}",
        )

    rows: list[tuple[int, str, str, str, str, str]] = []
    for row_num, row in enumerate(reader, start=2):  # row 1 = header
        cells = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        rows.append(
            (
                row_num,
                cells.get("project", ""),
                cells.get("line", ""),
                cells.get("equipment", ""),
                cells.get("n_shift", ""),
                cells.get("h_shift", ""),
            )
        )
    report = _import_equipment_rows(db, _Catalogue(db), rows)
    db.commit()
    record_operation(
        db,
        action="import",
        category="equipment",
        filename=file.filename or "equipment.csv",
        summary=f"{report.created} equipment created, {report.skipped_duplicates} skipped",
        user_id=admin.id,
    )
    return report


@router.post("/workbook", response_model=WorkbookReport)
async def import_workbook(admin: AdminUser, db: DbSession, file: UploadFile = File(...)) -> WorkbookReport:
    """One upload of the site's Excel KPI workbook: equipment catalogue + interventions history."""
    raw = await file.read()
    if len(raw) > MAX_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Excel file larger than 10 MB")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "File is not a readable .xlsx workbook")

    eq_sheet, eq_cols = _find_equipment_sheet(wb)
    iv_sheet, iv_cols = _find_interventions_sheet(wb)
    if eq_sheet is None and iv_sheet is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "No EQUIPEMENTS sheet (Équipement, PROJECT, N.SHIFT, H.SHIFT) and no GLOBAL sheet "
            "(Date, Équipement, Heure début, Heure fin) found in this workbook",
        )

    cat = _Catalogue(db)

    eq_report = ImportReport(created=0, skipped_duplicates=0, errors=[])
    if eq_sheet is not None:
        rows: list[tuple[int, str, str, str, str, str]] = []
        for row_num, row in enumerate(eq_sheet.iter_rows(min_row=2, values_only=True), start=2):
            equipment_name = _cell_str(row, eq_cols.get("equipment"))
            project_name = _cell_str(row, eq_cols.get("project"))
            if not equipment_name and not project_name:
                continue  # blank filler row
            rows.append(
                (
                    row_num,
                    project_name,
                    equipment_name,  # line = equipment (no line level in the Excel)
                    equipment_name,
                    _cell_str(row, eq_cols.get("n_shift")),
                    _cell_str(row, eq_cols.get("h_shift")),
                )
            )
        eq_report = _import_equipment_rows(db, cat, rows)

    iv_report = ImportReport(created=0, skipped_duplicates=0, errors=[])
    if iv_sheet is not None:
        iv_report = _import_interventions(db, cat, iv_sheet, iv_cols)

    db.commit()
    # Make the freshly imported history visible on dashboards immediately.
    db.execute(text("REFRESH MATERIALIZED VIEW kpi_weekly"))
    db.commit()
    record_operation(
        db,
        action="import",
        category="workbook",
        filename=file.filename or "workbook.xlsx",
        summary=(
            f"{eq_report.created} equipment, {iv_report.created} interventions imported "
            f"({eq_report.skipped_duplicates + iv_report.skipped_duplicates} duplicates skipped)"
        ),
        user_id=admin.id,
    )
    return WorkbookReport(equipment=eq_report, interventions=iv_report)


@router.post("/wipe-data", response_model=WipeReport)
def wipe_data(admin: AdminUser, db: DbSession) -> WipeReport:
    """Full factory reset: delete interventions, catalogue, targets, failure types,
    and every user EXCEPT the admin performing the wipe (you can't delete the
    account you're logged in with — that would lock everyone out)."""
    db.execute(delete(InterventionAudit))
    db.execute(delete(InterventionPart))
    db.execute(delete(InterventionSegment))
    n_interventions = db.execute(delete(Intervention)).rowcount or 0
    n_equipment = db.execute(delete(Equipment)).rowcount or 0
    n_lines = db.execute(delete(Line)).rowcount or 0
    n_projects = db.execute(delete(Project)).rowcount or 0
    n_targets = db.execute(delete(KpiTarget)).rowcount or 0
    n_failure_types = db.execute(delete(FailureType)).rowcount or 0
    # Interventions/audit (which reference users) are already gone; only the
    # data-operations trace still points at users — detach it before deleting them.
    db.execute(update(DataOperation).where(DataOperation.user_id != admin.id).values(user_id=None))
    n_users = db.execute(delete(User).where(User.id != admin.id)).rowcount or 0
    db.commit()
    # Empty the precomputed weekly KPI view immediately so dashboards reflect the wipe.
    db.execute(text("REFRESH MATERIALIZED VIEW kpi_weekly"))
    db.commit()
    return WipeReport(
        interventions=n_interventions,
        equipment=n_equipment,
        lines=n_lines,
        projects=n_projects,
        targets=n_targets,
        users=n_users,
        failure_types=n_failure_types,
    )
