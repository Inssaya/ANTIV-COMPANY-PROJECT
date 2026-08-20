# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Admin bulk-import (Excel workbook or CSV) + test-data wipe.

WHAT THE FILE MUST LOOK LIKE
============================
Two kinds of data can be imported, in any file format (.xlsx or .csv), in any
sheet, in any column order:

1. EQUIPMENT CATALOGUE — one row per machine
       required : PROJECT + Équipement  (a machine column: "Équipement",
                  "Machine", "Designation"… — or "Ligne"/"Line" if that is
                  where the machine name lives)
       optional : Ligne/Line   → defaults to the machine name
                  N.SHIFT      → defaults to 3
                  H.SHIFT      → defaults to 7.67

2. INTERVENTIONS HISTORY — one row per repair (the site's GLOBAL sheet)
       required : Date + Équipement + a Heure fin column (the column must
                  exist so repairs can be closed out, but a blank cell is
                  fine — that row is imported as still in progress rather
                  than rejected)
       optional : PROJECT (falls back to the machine's existing project),
                  CW, Type, Heure l'arrêt, Heure début, Description De
                  Problem, Action, Technicien (matricule), Pièces de
                  rechange, QTY

Everything else is tolerated on purpose, because real site workbooks are messy:

- The header does NOT have to be the first row — the first 15 rows of every
  sheet are scanned and the best-matching one wins (title/logo rows are fine).
- Accents, case, punctuation and spacing in headers are ignored:
  "Heure l'arrêt" == "HEURE D ARRET" == "heure_arret".
- Merged cells (a project or date written once for a block of rows) are
  forward-filled from the row above, and the number of fills is reported.
- Dates/times are read from real Excel cells, Excel serial numbers, or text
  ("12/03/2025", "2025-03-12", "8:30", "8h30", "0830").
- CSV: delimiter (`,` `;` tab `|`) and encoding (UTF-8/UTF-8-BOM/CP1252/Latin-1)
  are auto-detected — a French Excel "Save as CSV" works as-is.
- Unknown columns and blank filler rows are ignored, never fatal.

NOTHING IS EVER SILENT
======================
Every rejected row is reported with its row number, the column at fault, the
value that was found and why it was refused. `POST /api/import/check` runs the
exact same code inside a transaction that is rolled back, so an admin can see
what *would* happen (and every problem) before writing anything.
"""
import csv
import io
import re
import secrets
import unicodedata
from collections.abc import Callable, Iterator
from datetime import date as date_type
from datetime import datetime, time, timedelta
from itertools import islice
from zoneinfo import ZoneInfo

import openpyxl
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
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
    Prediction,
    Project,
    User,
    UserRole,
)
from ..security import hash_password
from .data import record_operation

router = APIRouter(prefix="/api/import", tags=["import"])

MAX_SIZE = 10 * 1024 * 1024
MAX_REPORTED_ERRORS = 60
HEADER_SCAN_ROWS = 15  # how deep to look for the header row in a sheet
MIN_HEADER_MATCHES = 2  # a row must map at least this many known columns to be a header
DEFAULT_N_SHIFT = 3
DEFAULT_H_SHIFT = 7.67
UTC = ZoneInfo("UTC")
EXCEL_EPOCH = datetime(1899, 12, 30)

# Formula results / placeholders that mean "no value" (filler rows below the data).
EXCEL_ERRORS = {"#N/A", "#REF!", "#VALUE!", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!", "N/A", "-", "--"}


# ---------------------------------------------------------------- header names

def _norm(value: object) -> str:
    """Header text → comparable key: lowercase, unaccented, punctuation → space.

    "Heure l'arrêt" → "heure l arret" · "N.SHIFT" → "n shift" · "Équipement " → "equipement"
    """
    if value is None:
        return ""
    s = unicodedata.normalize("NFKD", str(value))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


# Logical column → accepted header names (already normalized by _norm).
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "equipment": (
        "equipement", "equipment", "equipements", "machine", "machines", "nom machine",
        "machine name", "machine id", "nom de la machine", "nom equipement", "designation",
        "asset", "code machine", "poste",
    ),
    "project": ("project", "projet", "programme", "prj", "customer project"),
    "line": ("line", "ligne", "zone", "secteur", "segment", "atelier", "production line", "ligne de production"),
    "n_shift": ("n shift", "nshift", "nb shift", "nbr shift", "nombre de shift", "nombre shift", "shifts", "shift", "n equipe"),
    "h_shift": ("h shift", "hshift", "heure shift", "heures shift", "heures par shift", "duree shift", "h par shift"),
    "date": ("date", "date intervention", "date d intervention", "intervention date", "jour", "day"),
    "cw": ("cw", "semaine", "week", "num semaine", "n semaine", "no semaine"),
    "type": ("type", "type de panne", "type panne", "categorie", "failure type", "nature", "type d arret"),
    "stop": ("heure l arret", "heure d arret", "heure arret", "heure de l arret", "heure de arret", "arret", "stop", "stop time"),
    "start": ("heure debut", "heure de debut", "heure debut intervention", "debut", "start", "start time"),
    "end": ("heure fin", "heure de fin", "heure fin intervention", "fin", "end", "end time"),
    "tech": ("technicien", "technicien s", "technician", "matricule", "matricule technicien", "intervenant"),
    "problem": ("description de problem", "description du probleme", "description probleme", "description", "probleme", "panne", "cause"),
    "action": ("action", "actions", "action taken", "action corrective", "actions correctives", "action menee", "remede"),
    "part": ("pieces de rechange", "piece de rechange", "spare parts", "spare part", "parts", "pdr"),
    "qty": ("qty", "quantity", "quantite", "qte", "nombre"),
}

# Looser fallback when no alias matched exactly ("Description de problème rencontré"…).
COLUMN_PREFIXES: dict[str, tuple[str, ...]] = {
    "problem": ("description", "probleme"),
    "action": ("action",),
    "part": ("piece", "spare"),
    "tech": ("technicien", "matricule"),
    "equipment": ("equipement", "machine"),
    "project": ("projet", "project"),
}

# Human labels used in the diagnostics panel.
COLUMN_LABELS = {
    "equipment": "Équipement", "project": "PROJECT", "line": "Ligne", "n_shift": "N.SHIFT",
    "h_shift": "H.SHIFT", "date": "Date", "cw": "CW", "type": "Type", "stop": "Heure l'arrêt",
    "start": "Heure début", "end": "Heure fin", "tech": "Technicien", "problem": "Description",
    "action": "Action", "part": "Pièces de rechange", "qty": "QTY",
}


def _map_header(cells: tuple) -> tuple[dict[str, int], dict[str, str], list[str]]:
    """Map one candidate header row → ({logical: index}, {logical: header text}, ignored headers)."""
    labels = [(i, _norm(c), str(c).strip()) for i, c in enumerate(cells) if c is not None and str(c).strip()]
    col: dict[str, int] = {}
    seen: dict[str, str] = {}
    used: set[int] = set()

    for key, aliases in COLUMN_ALIASES.items():
        for i, norm, raw in labels:
            if i not in used and norm in aliases:
                col[key], seen[key] = i, raw
                used.add(i)
                break
    for key, prefixes in COLUMN_PREFIXES.items():
        if key in col:
            continue
        for i, norm, raw in labels:
            if i not in used and norm.startswith(prefixes):
                col[key], seen[key] = i, raw
                used.add(i)
                break

    ignored = [raw for i, _n, raw in labels if i not in used]
    return col, seen, ignored


def _detect_header(head: list[tuple]) -> tuple[int, dict[str, int], dict[str, str], list[str]]:
    """Pick the best header row in the first rows of a sheet.

    Returns (row number, 1-based; 0 = none found). Real workbooks put a title,
    a logo or an empty row above the header — row 1 is only the common case.
    """
    best_row, best = 0, ({}, {}, [])
    first_labels: list[str] = []
    for idx, row in enumerate(head, start=1):
        col, seen, ignored = _map_header(row)
        if not first_labels:
            first_labels = ignored
        if len(col) > len(best[0]):
            best_row, best = idx, (col, seen, ignored)
    if len(best[0]) < MIN_HEADER_MATCHES:
        # Nothing usable — still hand back the labels we saw, so the diagnostics
        # can show the admin what the sheet actually starts with.
        return 0, {}, {}, first_labels
    return best_row, best[0], best[1], best[2]


# ------------------------------------------------------------- cell conversion

def _clean(v: object) -> object | None:
    """Excel error strings and blank text become None so they never look like data."""
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        return None if not s or s.upper() in EXCEL_ERRORS else s
    return v


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else str(v)  # Excel gives 548.0 for a matricule
    if isinstance(v, (datetime, date_type, time)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    return str(v).strip()


_DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y/%m/%d", "%m/%d/%Y", "%d %b %Y", "%d %B %Y", "%b %d %Y",
)


def _as_date(v: object) -> date_type | None:
    """Real date cells, Excel serial numbers, and the usual text spellings."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date_type):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return (EXCEL_EPOCH + timedelta(days=float(v))).date() if 1 <= float(v) <= 100000 else None
    if not isinstance(v, str):
        return None

    s = v.strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s).date()
    except ValueError:
        pass
    for candidate in (s, s.split()[0], s.replace("\\", "/")):
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                pass
    if re.fullmatch(r"\d{5}(\.\d+)?", s):  # serial number stored as text
        return (EXCEL_EPOCH + timedelta(days=float(s))).date()
    return None


_TIME_FORMATS = ("%H:%M:%S", "%H:%M", "%H:%M:%S.%f", "%I:%M:%S %p", "%I:%M %p")


def _time_from_fraction(days: float) -> time:
    secs = round((days % 1) * 86400) % 86400
    return time(secs // 3600, secs % 3600 // 60, secs % 60)


def _as_time(v: object) -> time | None:
    """Time cells, Excel day-fractions, "8:30", "8h30", "0830", "8" — all accepted."""
    if isinstance(v, datetime):
        return v.time()
    if isinstance(v, time):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        f = float(v)
        if 0 <= f < 1:
            return _time_from_fraction(f)
        if 1 <= f <= 100000:  # a full datetime serial → keep the clock part
            return _time_from_fraction(f)
        if f == int(f) and 0 <= f <= 23:  # a bare hour
            return time(int(f))
        return None
    if not isinstance(v, str):
        return None

    s = v.strip().lower()
    if not s:
        return None
    m = re.fullmatch(r"(\d{1,2})\s*[h:]\s*(\d{1,2})?\s*(?:m(?:in)?)?", s)  # 8h30 / 8 h / 14:05
    if m:
        hh, mm = int(m.group(1)), int(m.group(2) or 0)
        return time(hh, mm) if hh < 24 and mm < 60 else None
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(s.upper() if "m" in s else s, fmt).time()
        except ValueError:
            pass
    if re.fullmatch(r"\d{1,2}[.,]\d{2}", s):  # 8.30 / 8,30 written as a clock
        hh, mm = (int(p) for p in re.split(r"[.,]", s))
        if hh < 24 and mm < 60:
            return time(hh, mm)
    if re.fullmatch(r"\d{3,4}", s):  # 830 / 0830
        hh, mm = int(s[:-2]), int(s[-2:])
        return time(hh, mm) if hh < 24 and mm < 60 else None
    if re.fullmatch(r"\d{1,2}", s):
        return time(int(s)) if int(s) < 24 else None
    try:  # "0,354166" — an Excel fraction that arrived as text
        f = float(s.replace(",", "."))
    except ValueError:
        return None
    return _time_from_fraction(f) if 0 <= f < 1 else None


def _as_float(v: object) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = _text(v).replace(" ", "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


# ------------------------------------------------------------------- reporting

class RowProblem(BaseModel):
    """One rejected (or repaired) row — row number, culprit column, value, reason."""

    sheet: str
    row: int
    column: str = ""
    value: str = ""
    reason: str
    fatal: bool = True  # False = the row was still imported, with a fallback


class ImportReport(BaseModel):
    sheet: str = ""
    created: int = 0
    updated: int = 0
    skipped_duplicates: int = 0
    skipped_blank: int = 0
    rejected: int = 0  # rows dropped
    repaired: int = 0  # rows imported after falling back to a default
    rows_read: int = 0
    problems: list[RowProblem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)  # flat text, kept for older clients

    def problem(self, row: int, column: str, value: object, reason: str, *, fatal: bool = True) -> None:
        if fatal:
            self.rejected += 1
        else:
            self.repaired += 1
        if len(self.problems) < MAX_REPORTED_ERRORS:
            self.problems.append(
                RowProblem(sheet=self.sheet, row=row, column=COLUMN_LABELS.get(column, column),
                           value=_text(value)[:80], reason=reason, fatal=fatal)
            )

    def finish(self) -> "ImportReport":
        self.errors = [
            f"Row {p.row}" + (f" · {p.column}" if p.column else "") + f": {p.reason}"
            + (f" (found: “{p.value}”)" if p.value else "")
            for p in self.problems
        ]
        hidden = self.rejected + self.repaired - len(self.problems)
        if hidden > 0:
            self.errors.append(f"… and {hidden} more row(s) with problems")
        return self


class SheetReport(BaseModel):
    """What the importer understood of one sheet — the first thing to read when an import 'fails'."""

    name: str
    role: str  # equipment | interventions | ignored
    header_row: int = 0
    columns: dict[str, str] = Field(default_factory=dict)  # human label → the header text found
    missing: list[str] = Field(default_factory=list)
    ignored_columns: list[str] = Field(default_factory=list)
    data_rows: int = 0
    reason: str = ""


class ImportDiagnostics(BaseModel):
    filename: str
    format: str  # xlsx | csv
    size_bytes: int = 0
    encoding: str = ""
    delimiter: str = ""
    sheets: list[SheetReport] = Field(default_factory=list)


class WorkbookReport(BaseModel):
    equipment: ImportReport
    interventions: ImportReport
    diagnostics: ImportDiagnostics
    dry_run: bool = False
    ok: bool = True
    message: str = ""


class WipeReport(BaseModel):
    interventions: int
    equipment: int
    lines: int
    projects: int
    targets: int
    users: int
    failure_types: int


# ------------------------------------------------------------------ the source

class _Grid:
    """A sheet-like view over rows — an Excel worksheet or a parsed CSV, same API."""

    def __init__(self, title: str, rows_from: Callable[[int], Iterator[tuple]]):
        self.title = title
        self.rows_from = rows_from

    def head(self, n: int = HEADER_SCAN_ROWS) -> list[tuple]:
        rows = self.rows_from(1)
        try:
            return [tuple(r) for r in islice(rows, n)]
        finally:
            # openpyxl holds the sheet's XML stream open until the generator is
            # closed — a workbook with many sheets would otherwise pile up handles.
            close = getattr(rows, "close", None)
            if close is not None:
                close()

    def rows(self, start: int) -> Iterator[tuple[int, tuple]]:
        for n, row in enumerate(self.rows_from(start), start=start):
            yield n, tuple(row)


class _RowReader:
    """Pulls the mapped columns out of a raw row and forward-fills merged cells.

    A project/date written once for a block of rows (merged cell) reaches
    openpyxl as None on every row but the first — without this, most of a real
    GLOBAL sheet would be rejected as "missing project".
    """

    CARRY = ("project", "line", "equipment", "date")

    def __init__(self, col: dict[str, int]):
        self.col = col
        self.carried: dict[str, object] = {}
        self.fills = 0

    def read(self, row: tuple) -> dict[str, object] | None:
        """Returns the row's values, or None when the row is entirely blank."""
        vals = {k: _clean(row[i]) if i < len(row) else None for k, i in self.col.items()}
        if all(v is None for v in vals.values()):
            return None
        filled = False
        for key in self.CARRY:
            if key not in self.col:
                continue
            if vals[key] is None:
                if key in self.carried:
                    vals[key] = self.carried[key]
                    filled = True
            else:
                self.carried[key] = vals[key]
        self.fills += filled
        return vals


# --------------------------------------------------------------- the catalogue

class _Catalogue:
    """Caches projects/lines/equipment and creates the missing ones."""

    def __init__(self, db: DbSession):
        self.db = db
        self.projects = {p.name: p for p in db.scalars(select(Project))}
        all_lines = list(db.scalars(select(Line)))
        self.lines = {(l.project_id, l.name): l for l in all_lines}
        lines_by_id = {l.id: l for l in all_lines}
        self.equipment = {
            (lines_by_id[e.line_id].project_id, e.name): e for e in db.scalars(select(Equipment))
        }
        # Machine name → its equipment rows, so an interventions sheet with no
        # PROJECT column can still be attached to the right machine.
        self.by_name: dict[str, list[Equipment]] = {}
        for (_pid, name), eq in self.equipment.items():
            self.by_name.setdefault(name, []).append(eq)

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

    def find_by_name(self, equipment_name: str) -> Equipment | None:
        """Unambiguous match on the machine name alone (used when PROJECT is absent)."""
        matches = self.by_name.get(equipment_name, [])
        return matches[0] if len(matches) == 1 else None

    def get_or_create_equipment(
        self,
        project_name: str,
        line_name: str,
        equipment_name: str,
        n_shift: int = DEFAULT_N_SHIFT,
        h_shift: float = DEFAULT_H_SHIFT,
    ) -> tuple[Equipment, bool]:
        """Returns (equipment, created)."""
        project = self.project(project_name)
        key = (project.id, equipment_name)
        eq = self.equipment.get(key)
        if eq is not None:
            return eq, False
        line = self.line(project, line_name or equipment_name)
        eq = Equipment(name=equipment_name, line_id=line.id, n_shift=n_shift, h_shift=round(h_shift, 2))
        self.db.add(eq)
        self.db.flush()
        self.equipment[key] = eq
        self.by_name.setdefault(equipment_name, []).append(eq)
        return eq, True


class _TechDirectory:
    """Users by matricule; auto-creates technician accounts for unknown badges."""

    def __init__(self, db: DbSession):
        self.db = db
        self.by_matricule = {u.matricule: u for u in db.scalars(select(User)) if u.matricule}
        self.fallback: User | None = db.scalar(select(User).where(User.email == "import@local"))
        self.created = 0
        self.unnamed = 0

    def resolve(self, raw: str) -> User:
        m = raw.strip()[:30]
        if not m:
            self.unnamed += 1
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
                email=f"tech{re.sub(r'[^a-z0-9]', '', m.lower()) or secrets.token_hex(4)}@local",
                password_hash=hash_password(secrets.token_hex(16)),
                role=UserRole.technician,
                is_active=True,
            )
            self.db.add(user)
            self.db.flush()
            self.by_matricule[m] = user
            self.created += 1
        return user


# ------------------------------------------------------------------ the passes

def _machine_name(vals: dict[str, object]) -> str:
    """The machine column, or the line column when the file has no separate one."""
    return _text(vals.get("equipment")) or _text(vals.get("line"))


def _import_equipment(cat: _Catalogue, grid: _Grid, header_row: int, col: dict[str, int]) -> ImportReport:
    rep = ImportReport(sheet=grid.title)
    reader = _RowReader(col)
    has_shifts = "n_shift" in col and "h_shift" in col

    for row_num, row in grid.rows(header_row + 1):
        vals = reader.read(row)
        if vals is None:
            rep.skipped_blank += 1
            continue
        rep.rows_read += 1

        equipment_name = _machine_name(vals)[:120]
        if not equipment_name:
            rep.problem(row_num, "equipment", "", "no machine name in this row")
            continue
        project_name = _text(vals.get("project"))[:120]
        if not project_name:
            rep.problem(row_num, "project", "", f"no project for machine “{equipment_name}”")
            continue
        line_name = (_text(vals.get("line")) or equipment_name)[:120]

        n_shift, h_shift = DEFAULT_N_SHIFT, DEFAULT_H_SHIFT
        explicit = False  # only an explicit, valid value may overwrite an existing machine
        raw_n, raw_h = vals.get("n_shift"), vals.get("h_shift")
        if raw_n is not None:
            n = _as_float(raw_n)
            if n is None or not (1 <= int(n) <= 10):
                rep.problem(row_num, "n_shift", raw_n, f"not a shift count between 1 and 10 — used {DEFAULT_N_SHIFT}", fatal=False)
            else:
                n_shift, explicit = int(n), True
        if raw_h is not None:
            h = _as_float(raw_h)
            if h is None or not (0 < h <= 24):
                rep.problem(row_num, "h_shift", raw_h, f"not a duration between 0 and 24 h — used {DEFAULT_H_SHIFT}", fatal=False)
            else:
                h_shift, explicit = h, True

        machine, created = cat.get_or_create_equipment(project_name, line_name, equipment_name, n_shift, h_shift)
        if created:
            rep.created += 1
        elif explicit and (machine.n_shift != n_shift or float(machine.h_shift) != round(h_shift, 2)):
            # Re-uploading a corrected catalogue must actually correct it.
            machine.n_shift, machine.h_shift = n_shift, round(h_shift, 2)
            rep.updated += 1
        else:
            rep.skipped_duplicates += 1

    if not has_shifts:
        rep.notes.append(f"No N.SHIFT/H.SHIFT column — every machine got the default {DEFAULT_N_SHIFT} × {DEFAULT_H_SHIFT} h")
    if reader.fills:
        rep.notes.append(f"{reader.fills} row(s) inherited project/line from the row above (merged cells)")
    return rep.finish()


def _import_interventions(db: DbSession, cat: _Catalogue, grid: _Grid, header_row: int, col: dict[str, int]) -> ImportReport:
    tz = ZoneInfo(get_settings().local_timezone)
    techs = _TechDirectory(db)
    reader = _RowReader(col)
    rep = ImportReport(sheet=grid.title)

    failure_types = {ft.name for ft in db.scalars(select(FailureType))}
    existing: dict[tuple[int, datetime], tuple[int, InterventionStatus]] = {
        (eq_id, _utc(stop)): (iv_id, iv_status)
        for iv_id, eq_id, stop, iv_status in db.execute(
            select(Intervention.id, Intervention.equipment_id, Intervention.stop_time, Intervention.status)
        )
    }
    new_equipment = 0
    still_open = 0
    closed_out = 0

    for row_num, row in grid.rows(header_row + 1):
        vals = reader.read(row)
        if vals is None:
            rep.skipped_blank += 1
            continue
        rep.rows_read += 1

        equipment_name = _machine_name(vals)[:120]
        day = _as_date(vals.get("date"))
        if day is None:
            rep.problem(row_num, "date", vals.get("date"),
                        "unreadable date — use a real date cell or 12/03/2025")
            continue
        if not equipment_name:
            rep.problem(row_num, "equipment", "", "no machine name in this row")
            continue

        raw_end, raw_start, raw_stop = vals.get("end"), vals.get("start"), vals.get("stop")
        end_t, start_t, stop_t = _as_time(raw_end), _as_time(raw_start), _as_time(raw_stop)
        if end_t is None and raw_end is not None:
            rep.problem(row_num, "end", raw_end, "unreadable end time")
            continue
        # A genuinely blank end time (not an unreadable one) means the repair
        # hasn't finished yet — imported as in_progress instead of rejected, so
        # it shows up for takeover like any other open repair (FR: "waiting
        # takeover" already handles active_technician_id = None).
        if start_t is None:
            start_t = stop_t  # repair start unknown → assume it began at the stop
            if raw_start is not None and start_t is not None:
                rep.problem(row_num, "start", raw_start, "unreadable time — the stop time was used instead", fatal=False)
        if start_t is None:
            rep.problem(row_num, "start", raw_start, "neither a readable stop time nor a repair start time")
            continue
        if stop_t is None:
            stop_t = start_t  # GLOBAL often leaves the stop column empty
            if raw_stop is not None:
                rep.problem(row_num, "stop", raw_stop, "unreadable time — the repair start was used instead", fatal=False)

        stop_dt = datetime.combine(day, stop_t, tzinfo=tz)
        start_dt = datetime.combine(day, start_t, tzinfo=tz)
        if start_dt < stop_dt:  # repair started after midnight
            start_dt += timedelta(days=1)

        end_dt: datetime | None = None
        if end_t is not None:
            end_dt = datetime.combine(day, end_t, tzinfo=tz)
            if end_dt < start_dt:  # repair finished after midnight
                end_dt += timedelta(days=1)

            downtime_h = (end_dt - stop_dt).total_seconds() / 3600
            if downtime_h <= 0:
                rep.problem(row_num, "end", end_t.isoformat(),
                            f"ends at the same instant it stopped ({stop_t.isoformat()}) — zero downtime")
                continue
            if downtime_h > 24:
                rep.problem(row_num, "end", end_t.isoformat(),
                            f"downtime of {downtime_h:.1f} h from {stop_t.isoformat()} exceeds the 24 h limit")
                continue

        # Attach to an existing machine when the sheet has no PROJECT column.
        project_name = _text(vals.get("project"))[:120]
        if project_name:
            equipment, created = cat.get_or_create_equipment(
                project_name, _text(vals.get("line"))[:120] or equipment_name, equipment_name
            )
            new_equipment += created
        else:
            equipment = cat.find_by_name(equipment_name)
            if equipment is None:
                rep.problem(row_num, "project", "",
                            f"no PROJECT column and machine “{equipment_name}” is unknown "
                            "(import the equipment catalogue first, or add a PROJECT column)")
                continue

        key = (equipment.id, _utc(stop_dt))
        prior = existing.get(key)
        if prior is not None:
            prior_id, prior_status = prior
            if prior_status == InterventionStatus.in_progress and end_dt is not None:
                # The row that was previously imported as still-open now has an
                # end time in the re-uploaded file — close it out instead of
                # skipping it as a duplicate.
                db.execute(
                    update(Intervention)
                    .where(Intervention.id == prior_id)
                    .values(end_time=end_dt, status=InterventionStatus.finished)
                )
                closed_out += 1
                rep.updated += 1
            else:
                rep.skipped_duplicates += 1
            continue
        existing[key] = (-1, InterventionStatus.finished if end_dt is not None else InterventionStatus.in_progress)

        failure = _text(vals.get("type"))[:60] or "Other"
        if failure not in failure_types:
            db.add(FailureType(name=failure, is_active=True))
            db.flush()
            failure_types.add(failure)

        cw_val = _as_float(vals.get("cw"))
        cw = int(cw_val) if cw_val is not None and 1 <= cw_val <= 53 else day.isocalendar().week
        if vals.get("cw") is not None and cw_val is not None and not (1 <= cw_val <= 53):
            rep.problem(row_num, "cw", vals.get("cw"), f"not a week number 1-53 — used week {cw}", fatal=False)

        if end_dt is None:
            still_open += 1

        intervention = Intervention(
            equipment_id=equipment.id,
            technician_id=techs.resolve(_text(vals.get("tech"))).id,
            cw=cw,
            date=day,
            stop_time=stop_dt,
            start_time=start_dt,
            end_time=end_dt,
            status=InterventionStatus.finished if end_dt is not None else InterventionStatus.in_progress,
            problem_description=_text(vals.get("problem")),
            action_taken=_text(vals.get("action")),
            failure_type=failure,
            # Legacy Excel has no explicit kind column: derive it from the old
            # convention (failure_type 'Preventive' = planned work, else breakdown).
            kind=InterventionKind.preventive if failure.lower().startswith("prevent") else InterventionKind.corrective,
        )
        db.add(intervention)

        part_name = _text(vals.get("part"))
        if part_name:
            qty = _as_float(vals.get("qty")) or 1.0
            db.flush()  # need intervention.id
            db.add(InterventionPart(intervention_id=intervention.id, part_name=part_name[:160], quantity=max(qty, 0.01)))
        rep.created += 1

    if techs.created:
        rep.notes.append(
            f"{techs.created} technician account(s) auto-created from matricules — "
            "set their names and passwords in Users"
        )
    if techs.unnamed:
        rep.notes.append(f"{techs.unnamed} row(s) had no technician — attributed to “Imported (no technician)”")
    if new_equipment:
        rep.notes.append(f"{new_equipment} machine(s) were created from this sheet (not in the catalogue)")
    if still_open:
        rep.notes.append(
            f"{still_open} row(s) had no end time and were imported as still in progress — "
            "they show up as waiting for takeover, not as finished repairs"
        )
    if closed_out:
        rep.notes.append(f"{closed_out} previously-open repair(s) were closed out using the end time in this file")
    if reader.fills:
        rep.notes.append(f"{reader.fills} row(s) inherited date/project/machine from the row above (merged cells)")
    return rep.finish()


# ----------------------------------------------------------- reading the file

def _decode(raw: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace"), "latin-1 (lossy)"


def _sniff_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        first = next((l for l in sample.splitlines() if l.strip()), "")
        return max(",;\t|", key=first.count) if first else ","


def _csv_grids(raw: bytes, filename: str) -> tuple[list[_Grid], ImportDiagnostics]:
    text_data, encoding = _decode(raw)
    if not text_data.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is empty.")
    delimiter = _sniff_delimiter(text_data[:8192])
    rows = [tuple(r) for r in csv.reader(io.StringIO(text_data), delimiter=delimiter)]
    diag = ImportDiagnostics(
        filename=filename, format="csv", size_bytes=len(raw),
        encoding=encoding, delimiter={"\t": "tab"}.get(delimiter, delimiter),
    )
    return [_Grid(filename, lambda start, rows=rows: iter(rows[start - 1:]))], diag


def _xlsx_grids(raw: bytes, filename: str) -> tuple[list[_Grid], ImportDiagnostics]:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 — openpyxl raises a zoo of exception types
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"This .xlsx could not be opened ({type(exc).__name__}). If it is password-protected, "
            "remove the protection; if it was renamed from .xls, re-save it as .xlsx from Excel.",
        )
    try:
        wb.reset_dimensions()  # some exporters declare a wrong sheet size → rows would be truncated
    except Exception:  # noqa: BLE001
        pass
    grids = [_Grid(ws.title, lambda start, ws=ws: ws.iter_rows(min_row=start, values_only=True)) for ws in wb.worksheets]
    return grids, ImportDiagnostics(filename=filename, format="xlsx", size_bytes=len(raw))


def _read_file(raw: bytes, filename: str) -> tuple[list[_Grid], ImportDiagnostics]:
    """Format is decided by content, not by the extension (files get renamed)."""
    if not raw:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The uploaded file is empty.")
    if len(raw) > MAX_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File larger than 10 MB.")
    if raw[:4] == b"PK\x03\x04":
        return _xlsx_grids(raw, filename)
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "This is a legacy Excel 97-2003 file (.xls), which cannot be read. "
            "Open it in Excel and use “Save as → Excel Workbook (.xlsx)”.",
        )
    if raw[:5] == b"%PDF-":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This is a PDF, not a spreadsheet.")
    return _csv_grids(raw, filename)


# ------------------------------------------------------------- classification

def _classify(grids: list[_Grid]) -> tuple[list[SheetReport], tuple | None, tuple | None]:
    """Decide which sheet holds the catalogue and which holds the history.

    Returns (per-sheet reports, equipment pick, interventions pick) where a pick
    is (grid, header_row, columns).
    """
    scanned = []
    for grid in grids:
        header_row, col, seen, ignored = _detect_header(grid.head())
        scanned.append((grid, header_row, col, seen, ignored))

    def has_machine(col: dict) -> bool:
        return "equipment" in col or "line" in col

    # A history sheet needs an end time: without it every row would be refused
    # one by one, when the real problem is the missing column.
    iv_candidates = [s for s in scanned if s[1] and has_machine(s[2]) and "date" in s[2] and "end" in s[2]]
    iv = max(
        iv_candidates,
        key=lambda s: (s[0].title.strip().upper() == "GLOBAL", "stop" in s[2], len(s[2])),
        default=None,
    )
    eq_candidates = [
        s for s in scanned
        if s[1] and has_machine(s[2]) and "project" in s[2] and s is not iv
    ]
    eq = max(
        eq_candidates,
        key=lambda s: ("n_shift" in s[2] and "h_shift" in s[2], "EQUIP" in s[0].title.upper(), len(s[2])),
        default=None,
    )

    reports: list[SheetReport] = []
    for entry in scanned:
        grid, header_row, col, seen, ignored = entry
        role = "equipment" if entry is eq else "interventions" if entry is iv else "ignored"
        missing, reason = [], ""
        if role == "ignored":
            if not header_row:
                reason = f"no recognizable header row in the first {HEADER_SCAN_ROWS} rows"
            else:
                for need, label in (("machine", "Équipement / Machine / Ligne"), ("project", "PROJECT"), ("date", "Date"), ("end", "Heure fin")):
                    ok = has_machine(col) if need == "machine" else need in col
                    if not ok:
                        missing.append(label)
                if entry in eq_candidates or entry in iv_candidates:
                    missing = []
                    reason = "usable, but another sheet was a better match"
                else:
                    reason = "not a catalogue or a history sheet — missing " + ", ".join(missing)
        reports.append(
            SheetReport(
                name=grid.title,
                role=role,
                header_row=header_row,
                columns={COLUMN_LABELS.get(k, k): v for k, v in seen.items()},
                missing=missing,
                ignored_columns=ignored[:25],
                reason=reason,
            )
        )
    eq_pick = (eq[0], eq[1], eq[2]) if eq else None
    iv_pick = (iv[0], iv[1], iv[2]) if iv else None
    return reports, eq_pick, iv_pick


def _refresh_kpi_view(db: DbSession) -> None:
    """Postgres only — a SQLite session (tests) has no materialized view."""
    if db.get_bind().dialect.name != "postgresql":
        return
    db.execute(text("REFRESH MATERIALIZED VIEW kpi_weekly"))
    db.commit()


def _process(db: DbSession, admin_id: int, filename: str, raw: bytes, *, dry_run: bool) -> WorkbookReport:
    grids, diag = _read_file(raw, filename)
    sheets, eq_pick, iv_pick = _classify(grids)
    diag.sheets = sheets

    cat = _Catalogue(db)
    eq_report = ImportReport()
    iv_report = ImportReport()
    if eq_pick:
        eq_report = _import_equipment(cat, *eq_pick)
    if iv_pick:
        iv_report = _import_interventions(db, cat, *iv_pick)

    for sheet in sheets:
        if sheet.role == "equipment":
            sheet.data_rows = eq_report.rows_read
        elif sheet.role == "interventions":
            sheet.data_rows = iv_report.rows_read

    ok = bool(eq_pick or iv_pick)
    if not ok:
        looked = "; ".join(
            f"“{s.name}” (header row {s.header_row or '—'}: "
            + (", ".join(s.columns.values()) or "nothing recognized")
            + (f" — missing {', '.join(s.missing)}" if s.missing else "")
            + ")"
            for s in sheets
        ) or "no sheet at all"
        message = (
            "Nothing could be imported: no sheet has the columns needed. "
            "A catalogue sheet needs PROJECT + Équipement; a history sheet needs "
            "Date + Équipement + Heure fin. What was found → " + looked
        )
    else:
        imported = eq_report.created + iv_report.created + eq_report.updated
        rejected = eq_report.rejected + iv_report.rejected
        duplicates = eq_report.skipped_duplicates + iv_report.skipped_duplicates
        verb = "would be imported" if dry_run else "imported"
        message = (
            f"{eq_report.created} machine(s) and {iv_report.created} intervention(s) {verb}"
            + (f", {eq_report.updated} machine(s) updated" if eq_report.updated else "")
            + (f", {rejected} row(s) rejected" if rejected else "")
            + (f", {duplicates} already present" if duplicates else "")
        )
        if imported == 0 and rejected:
            ok = False

    if dry_run:
        db.rollback()
    else:
        db.commit()
        _refresh_kpi_view(db)
        record_operation(
            db,
            action="import",
            category=diag.format,
            filename=filename,
            summary=message[:250],
            user_id=admin_id,
        )
    return WorkbookReport(
        equipment=eq_report, interventions=iv_report, diagnostics=diag,
        dry_run=dry_run, ok=ok, message=message,
    )


# ------------------------------------------------------------------ endpoints

@router.post("/file", response_model=WorkbookReport)
async def import_file(admin: AdminUser, db: DbSession, file: UploadFile = File(...)) -> WorkbookReport:
    """Import an .xlsx workbook or a .csv — the format and the sheets are detected."""
    raw = await file.read()
    return _process(db, admin.id, file.filename or "upload", raw, dry_run=False)


@router.post("/check", response_model=WorkbookReport)
async def check_file(admin: AdminUser, db: DbSession, file: UploadFile = File(...)) -> WorkbookReport:
    """Dry run: same parsing, same validation, same report — then everything is rolled back."""
    raw = await file.read()
    try:
        return _process(db, admin.id, file.filename or "upload", raw, dry_run=True)
    finally:
        db.rollback()


@router.post("/workbook", response_model=WorkbookReport)
async def import_workbook(admin: AdminUser, db: DbSession, file: UploadFile = File(...)) -> WorkbookReport:
    """Kept for older clients — identical to POST /api/import/file."""
    raw = await file.read()
    return _process(db, admin.id, file.filename or "workbook.xlsx", raw, dry_run=False)


@router.post("/equipment", response_model=ImportReport)
async def import_equipment_csv(admin: AdminUser, db: DbSession, file: UploadFile = File(...)) -> ImportReport:
    """Kept for older clients: returns only the equipment half of the report."""
    raw = await file.read()
    report = _process(db, admin.id, file.filename or "equipment.csv", raw, dry_run=False)
    if not report.ok and report.equipment.rows_read == 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, report.message)
    return report.equipment


@router.post("/wipe-data", response_model=WipeReport)
def wipe_data(admin: AdminUser, db: DbSession) -> WipeReport:
    """Full factory reset: delete interventions, catalogue, targets, failure types,
    and every user EXCEPT the admin performing the wipe (you can't delete the
    account you're logged in with — that would lock everyone out)."""
    db.execute(delete(InterventionAudit))
    db.execute(delete(InterventionPart))
    db.execute(delete(InterventionSegment))
    n_interventions = db.execute(delete(Intervention)).rowcount or 0
    # Predictions reference equipment.id — deleting equipment first would hit
    # the foreign key and 500 the whole wipe. A prediction for equipment that
    # no longer exists is meaningless anyway, so it goes with the rest.
    db.execute(delete(Prediction))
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
    _refresh_kpi_view(db)
    return WipeReport(
        interventions=n_interventions,
        equipment=n_equipment,
        lines=n_lines,
        projects=n_projects,
        targets=n_targets,
        users=n_users,
        failure_types=n_failure_types,
    )
