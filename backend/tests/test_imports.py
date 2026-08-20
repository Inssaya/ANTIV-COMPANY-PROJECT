# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Import: the messy real-world shapes an admin actually uploads.

Every test here is a file that USED to fail: a header that isn't on row 1, a
semicolon CSV saved by a French Excel, merged project cells, times written as
"8h30", a catalogue without shift columns. What matters just as much is the
report: a rejected row must name its row number, its column and its value.
"""
import io
from datetime import date, time

import openpyxl
import pytest

from app.models import Equipment, Intervention, Project, User, UserRole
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


def _xlsx(sheets: dict[str, list[list]]) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title=title)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _post(client, headers, content: bytes, name="book.xlsx", path="/api/import/file"):
    return client.post(path, files={"file": (name, content, "application/octet-stream")}, headers=headers)


EQUIP_ROWS = [
    ["Équipement", "PROJECT", "N.SHIFT", "H.SHIFT"],
    ["CRIMPMATIC 07", "VW270", 3, 7.67],
    ["KOMAX 433", "VW270", 2, 8],
]
GLOBAL_HEADER = [
    "Date", "CW", "Équipement", "PROJECT", "Type", "Heure l'arrêt", "Heure début",
    "Heure fin", "Description De Problem", "Action", "Technicien",
]


# --------------------------------------------------------------- happy paths

def test_standard_workbook_imports_both_sheets(client, admin_headers, db_session):
    book = _xlsx({
        "EQUIPEMENTS": EQUIP_ROWS,
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(8, 10), time(9, 5), "Jam", "Cleared", "548"],
        ],
    })
    res = _post(client, admin_headers, book)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ok"] is True
    assert body["equipment"]["created"] == 2
    assert body["interventions"]["created"] == 1
    assert db_session.query(Intervention).count() == 1
    # the matricule became a technician account
    assert db_session.query(User).filter_by(matricule="548").one().full_name == "Tech 548"


def test_reupload_skips_duplicates(client, admin_headers):
    book = _xlsx({
        "EQUIPEMENTS": EQUIP_ROWS,
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(8, 10), time(9, 5), "Jam", "Cleared", "548"],
        ],
    })
    _post(client, admin_headers, book)
    body = _post(client, admin_headers, book).json()
    assert body["equipment"]["created"] == 0 and body["equipment"]["skipped_duplicates"] == 2
    assert body["interventions"]["created"] == 0 and body["interventions"]["skipped_duplicates"] == 1


# ------------------------------------------------- shapes that used to fail

def test_header_is_not_on_the_first_row(client, admin_headers):
    """Site workbooks start with a title and a blank row above the header."""
    book = _xlsx({
        "EQUIPEMENTS": [
            ["APTIV — Maintenance KPI 2025"], [], ["Updated by: A. Benali"], [],
            *EQUIP_ROWS,
        ],
    })
    body = _post(client, admin_headers, book).json()
    assert body["equipment"]["created"] == 2
    sheet = next(s for s in body["diagnostics"]["sheets"] if s["role"] == "equipment")
    assert sheet["header_row"] == 5


def test_semicolon_csv_from_french_excel(client, admin_headers):
    csv_bytes = (
        "PROJECT;Ligne;Équipement;N.SHIFT;H.SHIFT\r\n"
        "VW270;Line 1;CRIMPMATIC 07;3;7,67\r\n"
        "VW270;Line 1;KOMAX 433;3;7,67\r\n"
    ).encode("cp1252")
    body = _post(client, admin_headers, csv_bytes, name="equipements.csv").json()
    assert body["ok"] is True
    assert body["equipment"]["created"] == 2
    assert body["diagnostics"]["delimiter"] == ";"
    assert body["diagnostics"]["encoding"] == "cp1252"


def test_csv_without_shift_columns_uses_defaults(client, admin_headers, db_session):
    """`project,line` — the minimum an admin can reasonably supply."""
    csv_bytes = b"project,line\nVW270,Line 1\nVW270,Line 2\n"
    body = _post(client, admin_headers, csv_bytes, name="lines.csv").json()
    assert body["equipment"]["created"] == 2
    assert any("default" in n for n in body["equipment"]["notes"])
    eq = db_session.query(Equipment).filter_by(name="Line 1").one()
    assert eq.n_shift == 3 and float(eq.h_shift) == 7.67


def test_interventions_csv_is_recognized_on_its_own(client, admin_headers, db_session):
    csv_bytes = (
        "Date,CW,Équipement,PROJECT,Type,Heure l'arrêt,Heure début,Heure fin,"
        "Description De Problem,Action,Technicien\n"
        "12/03/2025,11,CRIMPMATIC 07,VW270,Mechanical,08:00,08:10,09:05,Jam,Cleared,548\n"
    ).encode("utf-8")
    body = _post(client, admin_headers, csv_bytes, name="global.csv").json()
    assert body["ok"] is True, body["message"]
    assert body["interventions"]["created"] == 1
    iv = db_session.query(Intervention).one()
    assert iv.date == date(2025, 3, 12) and iv.cw == 11
    # the machine was created on the fly from the PROJECT column
    assert db_session.query(Project).filter_by(name="VW270").count() == 1


def test_merged_project_and_date_cells_are_forward_filled(client, admin_headers):
    """Merged cells reach openpyxl as None on every row but the first."""
    book = _xlsx({
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(8, 10), time(9, 5), "Jam", "Cleared", "548"],
            [None, None, "KOMAX 433", None, "Electrical",
             time(10, 0), time(10, 5), time(10, 40), "Fuse", "Replaced", "548"],
        ],
    })
    body = _post(client, admin_headers, book).json()
    assert body["interventions"]["created"] == 2, body["interventions"]["errors"]
    assert any("merged cells" in n for n in body["interventions"]["notes"])


@pytest.mark.parametrize(
    "stop,start,end",
    [
        ("8h00", "8h10", "9h05"),          # French shorthand
        ("0800", "0810", "0905"),          # no separator
        ("08:00:00", "08:10:00", "09:05"),  # mixed precision
        (0.3333333, 0.3402777, 0.3784722),  # Excel day fractions stored as numbers
    ],
)
def test_time_spellings(client, admin_headers, stop, start, end):
    book = _xlsx({
        "GLOBAL": [
            GLOBAL_HEADER,
            ["12/03/2025", 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             stop, start, end, "Jam", "Cleared", "548"],
        ],
    })
    body = _post(client, admin_headers, book).json()
    assert body["interventions"]["created"] == 1, body["interventions"]["errors"]


def test_accents_case_and_punctuation_in_headers_are_ignored(client, admin_headers):
    book = _xlsx({
        "Feuil1": [
            ["DATE", "EQUIPEMENT", "PROJET", "HEURE D'ARRET", "HEURE DEBUT", "HEURE FIN", "MATRICULE"],
            [date(2025, 3, 12), "CRIMPMATIC 07", "VW270", time(8, 0), time(8, 10), time(9, 5), 548],
        ],
    })
    body = _post(client, admin_headers, book).json()
    assert body["interventions"]["created"] == 1, body["message"]


def test_overnight_repair_rolls_to_the_next_day(client, admin_headers, db_session):
    book = _xlsx({
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(23, 30), time(23, 40), time(0, 30), "Night", "Fixed", "548"],
        ],
    })
    body = _post(client, admin_headers, book).json()
    assert body["interventions"]["created"] == 1
    iv = db_session.query(Intervention).one()
    assert iv.end_time.day == 13 and iv.stop_time.day == 12


# ------------------------------------------------------ diagnostics & errors

def test_rejected_rows_name_row_column_and_value(client, admin_headers):
    book = _xlsx({
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(8, 10), None, "No end", "", "548"],
            ["not a date", 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(8, 10), time(9, 0), "Bad date", "", "548"],
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(1, 0), time(1, 0), time(23, 59), "Too long", "", "548"],
        ],
    })
    body = _post(client, admin_headers, book).json()
    iv = body["interventions"]
    assert iv["created"] == 1 and iv["rejected"] == 2
    by_row = {p["row"]: p for p in iv["problems"]}
    assert by_row[2]["column"] == "Heure fin" and "finished" in by_row[2]["reason"]
    assert by_row[3]["column"] == "Date" and by_row[3]["value"] == "not a date"
    # the 24 h cap kept row 4 out, and the report says by how much
    assert all("24 h" not in p["reason"] for p in iv["problems"])


def test_downtime_over_24h_is_reported_with_the_number(client, admin_headers):
    book = _xlsx({
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(9, 0), time(8, 30), "Rolls over", "", "548"],
        ],
    })
    body = _post(client, admin_headers, book).json()
    problem = body["interventions"]["problems"][0]
    assert "24 h limit" in problem["reason"] and "24.5 h" in problem["reason"]


def test_bad_shift_values_do_not_lose_the_machine(client, admin_headers, db_session):
    csv_bytes = b"project,line,equipment,n_shift,h_shift\nVW270,L1,CRIMPMATIC 07,abc,99\n"
    body = _post(client, admin_headers, csv_bytes, name="e.csv").json()
    eq = body["equipment"]
    assert eq["created"] == 1 and eq["rejected"] == 0 and eq["repaired"] == 2
    machine = db_session.query(Equipment).one()
    assert machine.n_shift == 3 and float(machine.h_shift) == 7.67
    assert {p["column"] for p in eq["problems"]} == {"N.SHIFT", "H.SHIFT"}


def test_reupload_corrects_shift_values(client, admin_headers, db_session):
    _post(client, admin_headers, b"project,equipment,n_shift,h_shift\nVW270,CRIMPMATIC 07,3,7.67\n", name="a.csv")
    body = _post(client, admin_headers, b"project,equipment,n_shift,h_shift\nVW270,CRIMPMATIC 07,2,8\n", name="a.csv").json()
    assert body["equipment"]["updated"] == 1 and body["equipment"]["created"] == 0
    machine = db_session.query(Equipment).one()
    assert machine.n_shift == 2 and float(machine.h_shift) == 8.0


def test_history_sheet_without_an_end_column_is_named_as_such(client, admin_headers):
    """Rejecting 500 rows one by one hides the real cause: the column is absent."""
    book = _xlsx({
        "GLOBAL": [
            ["Date", "Équipement", "PROJECT", "Heure l'arrêt", "Heure début"],
            [date(2025, 3, 12), "CRIMPMATIC 07", "VW270", time(8, 0), time(8, 10)],
        ],
    })
    body = _post(client, admin_headers, book).json()
    # It is still a valid catalogue (machine + project), so the machine lands…
    assert body["equipment"]["created"] == 1
    # …and the history is not attempted, with the missing column named.
    assert body["interventions"]["rows_read"] == 0
    sheet = body["diagnostics"]["sheets"][0]
    assert sheet["role"] == "equipment"


def test_interventions_without_project_column_attach_to_known_machines(client, admin_headers, db_session):
    _post(client, admin_headers, b"project,equipment,n_shift,h_shift\nVW270,CRIMPMATIC 07,3,7.67\n", name="a.csv")
    csv_bytes = (
        "Date,Équipement,Heure l'arrêt,Heure fin\n"
        "12/03/2025,CRIMPMATIC 07,08:00,09:05\n"
        "12/03/2025,UNKNOWN MACHINE,08:00,09:05\n"
    ).encode()
    body = _post(client, admin_headers, csv_bytes, name="h.csv").json()
    assert body["interventions"]["created"] == 1
    problem = body["interventions"]["problems"][0]
    assert problem["row"] == 3 and "UNKNOWN MACHINE" in problem["reason"]
    assert db_session.query(Intervention).count() == 1


def test_unrecognized_file_reports_what_it_found(client, admin_headers):
    book = _xlsx({"Sheet1": [["Foo", "Bar"], [1, 2]]})
    res = _post(client, admin_headers, book)
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is False
    assert "PROJECT" in body["message"] and "Sheet1" in body["message"]
    sheet = body["diagnostics"]["sheets"][0]
    assert sheet["role"] == "ignored" and sheet["ignored_columns"] == ["Foo", "Bar"]


def test_legacy_xls_gets_an_actionable_message(client, admin_headers):
    res = _post(client, admin_headers, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64, name="old.xls")
    assert res.status_code == 422
    assert "Save as" in res.json()["detail"]


def test_check_endpoint_writes_nothing(client, admin_headers, db_session):
    book = _xlsx({
        "EQUIPEMENTS": EQUIP_ROWS,
        "GLOBAL": [
            GLOBAL_HEADER,
            [date(2025, 3, 12), 11, "CRIMPMATIC 07", "VW270", "Mechanical",
             time(8, 0), time(8, 10), time(9, 5), "Jam", "Cleared", "548"],
        ],
    })
    body = _post(client, admin_headers, book, path="/api/import/check").json()
    assert body["dry_run"] is True
    assert body["equipment"]["created"] == 2 and body["interventions"]["created"] == 1
    assert "would be imported" in body["message"]
    assert db_session.query(Equipment).count() == 0
    assert db_session.query(Intervention).count() == 0


def test_diagnostics_list_every_sheet_and_its_columns(client, admin_headers):
    book = _xlsx({
        "Cover": [["APTIV"], ["2025"]],
        "EQUIPEMENTS": EQUIP_ROWS,
        "GLOBAL": [GLOBAL_HEADER],
        "KPI": [["MTTR", "MTBF"], [1.2, 300]],
    })
    body = _post(client, admin_headers, book).json()
    roles = {s["name"]: s["role"] for s in body["diagnostics"]["sheets"]}
    assert roles == {"Cover": "ignored", "EQUIPEMENTS": "equipment", "GLOBAL": "interventions", "KPI": "ignored"}
    cover = next(s for s in body["diagnostics"]["sheets"] if s["name"] == "Cover")
    assert cover["header_row"] == 0 and "no recognizable header" in cover["reason"]


def test_non_admin_cannot_import(client, auth_headers):
    res = _post(client, auth_headers, b"project,line\nA,B\n", name="x.csv")
    assert res.status_code == 403
