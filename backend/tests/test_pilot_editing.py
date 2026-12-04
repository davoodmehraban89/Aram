from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook

from aram_backend.pilot_editing import (
    InvalidAccountError,
    InvalidCompanyError,
    InvalidNoteError,
    make_account,
    make_company,
    make_note,
)
from aram_backend.pilot_engine import build_report, export_working_workbook, parse_pilot_model
from aram_backend.pilot_store import PilotSessionStore
from test_pilot_engine import build_balanced_workbook


def _session():
    store = PilotSessionStore()
    model = parse_pilot_model(build_balanced_workbook())
    return store, store.create(model, source="upload", filename="t.xlsx")


# ----------------------------------------------------------- domain validators
def test_make_account_derives_closing_and_never_invents():
    account = make_account(
        full_code="60", name="حساب جدید", general_code="60", general_name="کل",
        opening="100", debit="50", credit="20", source_row=900001,
    )
    assert account.closing == 130  # 100 + 50 - 20, derived not guessed
    assert account.opening + account.debit - account.credit == account.closing


def test_make_account_rejects_bad_values():
    import pytest
    with pytest.raises(InvalidAccountError):
        make_account(full_code="", name="x", general_code="1", general_name="g",
                     opening=0, debit=0, credit=0, source_row=1)
    with pytest.raises(InvalidAccountError):
        make_account(full_code="1", name="x", general_code="1", general_name="g",
                     opening="NaN", debit=0, credit=0, source_row=1)
    with pytest.raises(InvalidAccountError):
        make_account(full_code="1", name="x", general_code="1", general_name="g",
                     opening=0, debit=0, credit=0, source_row=0)


def test_make_note_and_company_validation():
    import pytest
    note = make_note(statement="BS", section="Assets", note_number="07", note_title="یادداشت جدید")
    assert note.key == ("BS", "Assets", "07", "")
    with pytest.raises(InvalidNoteError):
        make_note(statement="XX", section="Assets", note_number="1", note_title="t")
    with pytest.raises(InvalidNoteError):
        make_note(statement="BS", section="Assets", note_number="1", note_title="t",
                  subnote_code="A", subnote_title="")
    company = make_company(code="C9", name="شرکت عمومی", fiscal_year=1405)
    assert company.fiscal_year == 1405
    with pytest.raises(InvalidCompanyError):
        make_company(code="C9", name="x", fiscal_year=-1)


# ------------------------------------------------------------- account CRUD
def test_add_account_enters_exception_queue_then_maps():
    store, session = _session()
    store.add_account(session.id, full_code="60", name="هزینه جدید", general_code="60",
                      general_name="هزینه‌ها", opening=0, debit=5, credit=0, actor="tester")
    report = build_report(session.working, session.mappings)
    assert "60" in {e["account_code"] for e in report["exceptions"]}
    assert report["status"]["label"] == "INCOMPLETE"
    # map it to the expense note; equation stays closed because TB now has +5
    store.set_mapping(session.id, "60", statement="IS", section="Expenses", note_number="05", actor="tester")
    report = build_report(session.working, session.mappings)
    assert report["totals"]["expenses"] == "15"
    assert session.audit_trail[-2]["action"] == "add_account"


def test_add_duplicate_account_rejected():
    import pytest

    from aram_backend.pilot_editing import DuplicateAccountError
    store, session = _session()
    with pytest.raises(DuplicateAccountError):
        store.add_account(session.id, full_code="10", name="تکراری", general_code="10",
                          general_name="کل", opening=0, debit=0, credit=0)


def test_rename_account_carries_mapping_forward():
    store, session = _session()
    store.rename_account(session.id, "10", "1001", actor="tester")
    assert "10" not in session.working.accounts
    assert "1001" in session.working.accounts
    assert session.mappings["1001"].account_code == "1001"
    assert session.mappings["1001"].note_number == "01"
    report = build_report(session.working, session.mappings)
    assert report["totals"]["assets"] == "100"
    assert report["status"]["complete"]


def test_update_and_delete_account():
    store, session = _session()
    store.update_account(session.id, "50", name="هزینه ویرایش‌شده", general_code="50",
                         general_name="هزینه‌ها", opening=0, debit=12, credit=0, actor="tester")
    assert session.working.accounts["50"].closing == 12
    store.delete_account(session.id, "50", actor="tester")
    assert "50" not in session.working.accounts
    assert "50" not in session.mappings
    report = build_report(session.working, session.mappings)
    assert "50" not in {e["account_code"] for e in report["exceptions"]}


# --------------------------------------------------------------- note CRUD
def test_add_note_and_subnote_then_map_new_account_to_them():
    store, session = _session()
    store.add_note(session.id, make_note(statement="BS", section="Assets", note_number="06",
                                         note_title="سرمایه‌گذاری جدید"), actor="tester")
    store.add_note(session.id, make_note(statement="BS", section="Assets", note_number="06",
                                         note_title="سرمایه‌گذاری جدید", subnote_code="01",
                                         subnote_title="زیربخش الف"), actor="tester")
    store.add_account(session.id, full_code="15", name="سرمایه‌گذاری", general_code="15",
                      general_name="دارایی", opening=0, debit=0, credit=0, actor="tester")
    store.set_mapping(session.id, "15", statement="BS", section="Assets",
                      note_number="06", subnote_code="01", actor="tester")
    report = build_report(session.working, session.mappings)
    assets = report["statements"]["BS"]["sections"][0]
    sub = [ln for ln in assets["lines"] if ln["note_number"] == "06" and ln["subnote_code"] == "01"]
    assert sub and sub[0]["accounts"][0]["code"] == "15"


def test_delete_note_in_use_is_blocked():
    import pytest

    from aram_backend.pilot_editing import NoteInUseError
    store, session = _session()
    with pytest.raises(NoteInUseError):
        store.delete_note(session.id, ("BS", "Assets", "01", ""), actor="tester")
    # after clearing the mapping, deletion succeeds
    store.clear_mapping(session.id, "10", actor="tester")
    store.delete_note(session.id, ("BS", "Assets", "01", ""), actor="tester")
    assert ("BS", "Assets", "01", "") not in session.working.notes


def test_update_note_title():
    store, session = _session()
    key = ("BS", "Assets", "01", "")
    store.update_note(session.id, key, make_note(statement="BS", section="Assets",
                      note_number="01", note_title="عنوان تازه"), actor="tester")
    assert session.working.notes[key].note_title == "عنوان تازه"


# ------------------------------------------------------------- company edit
def test_company_is_generic_and_editable():
    store, session = _session()
    store.update_company(session.id, make_company(code="GAS-01", name="شرکت انتقال گاز نمونه",
                         fiscal_year=1404, unit="میلیون ریال"), actor="tester")
    assert session.working.company.name == "شرکت انتقال گاز نمونه"
    report = build_report(session.working, session.mappings)
    assert report["company"]["code"] == "GAS-01"
    # and equally any other company
    store.update_company(session.id, make_company(code="ANY-99", name="هر شرکت دیگر",
                         fiscal_year=1405), actor="tester")
    assert session.working.company.code == "ANY-99"


# ------------------------------------------------- save / reload round-trip
def test_workspace_round_trip_is_lossless():
    store, session = _session()
    # make edits: add account+note, map, rename, edit company
    store.add_note(session.id, make_note(statement="IS", section="Expenses", note_number="06",
                                         note_title="هزینه تازه"), actor="tester")
    store.add_account(session.id, full_code="55", name="هزینه تازه", general_code="55",
                      general_name="هزینه‌ها", opening=0, debit=0, credit=0, actor="tester")
    store.set_mapping(session.id, "55", statement="IS", section="Expenses", note_number="06",
                      approval_status="Approved", reviewer="بازبین", actor="tester")
    store.rename_account(session.id, "10", "1001", actor="tester")
    store.update_company(session.id, make_company(code="NEW", name="شرکت بازطراحی‌شده",
                         fiscal_year=1406, unit="ریال"), actor="tester")

    before = build_report(session.working, session.mappings)
    saved = export_working_workbook(session.working)

    # The saved workbook must pass preflight and rebuild the same state.
    reloaded = parse_pilot_model(saved)
    after = build_report(reloaded, reloaded.mappings)
    assert after["totals"] == before["totals"]
    assert after["status"] == before["status"]
    assert after["company"]["code"] == "NEW"
    assert after["company"]["fiscal_year"] == 1406
    assert "1001" in reloaded.accounts
    assert reloaded.mappings["55"].approval_status == "Approved"
    assert ("IS", "Expenses", "06", "") in reloaded.notes


def test_workspace_export_is_preflight_valid():
    from aram_backend.pilot_workbook import preflight_pilot_workbook
    store, session = _session()
    data = export_working_workbook(session.working)
    result = preflight_pilot_workbook(data)
    assert result.valid, result.issues
    book = load_workbook(BytesIO(data))
    assert "Company" in book.sheetnames and "Mapping" in book.sheetnames
    book.close()


# ------------------------------------------------------------------ API CRUD
def test_api_account_note_company_crud_and_workspace(pilot_client):
    client = pilot_client
    sid = client.post("/api/v1/pilot/demo").json()["session"]["id"]
    base = f"/api/v1/pilot/sessions/{sid}"

    # add a note + subnote
    assert client.post(f"{base}/notes", json={
        "statement": "BS", "section": "Assets", "note_number": "20",
        "note_title": "دارایی نامشهود", "actor": "tester",
    }).status_code == 200
    assert client.post(f"{base}/notes", json={
        "statement": "BS", "section": "Assets", "note_number": "20",
        "note_title": "دارایی نامشهود", "subnote_code": "01",
        "subnote_title": "سرقفلی", "actor": "tester",
    }).status_code == 200
    # duplicate note -> 409
    assert client.post(f"{base}/notes", json={
        "statement": "BS", "section": "Assets", "note_number": "20", "note_title": "x",
    }).status_code == 409

    # add an account and map it to the subnote
    assert client.post(f"{base}/accounts", json={
        "full_code": "1201", "name": "سرقفلی", "general_code": "12",
        "general_name": "دارایی نامشهود", "opening": 0, "debit": 0, "credit": 0,
        "actor": "tester",
    }).status_code == 200
    assert client.put(f"{base}/mappings/1201", json={
        "statement": "BS", "section": "Assets", "note_number": "20", "subnote_code": "01",
        "actor": "tester",
    }).status_code == 200
    # duplicate account -> 409
    assert client.post(f"{base}/accounts", json={
        "full_code": "1201", "name": "x", "general_code": "12", "general_name": "g",
    }).status_code == 409

    # rename carries mapping
    assert client.post(f"{base}/accounts/1201/rename", json={"new_code": "1299"}).status_code == 200
    body = client.get(base).json()
    acc = {a["code"]: a for a in body["accounts"]}
    assert "1299" in acc and acc["1299"]["mapping"]["note_number"] == "20"

    # edit company to a totally different generic company
    assert client.put(f"{base}/company", json={
        "code": "OTHER", "name": "شرکت دیگر", "fiscal_year": 1405, "unit": "ریال",
    }).status_code == 200
    assert client.get(base).json()["report"]["company"]["code"] == "OTHER"

    # delete note in use -> 409 ; delete account then note succeeds
    assert client.delete(f"{base}/notes", params={
        "statement": "BS", "section": "Assets", "note_number": "20", "subnote_code": "01",
    }).status_code == 409
    assert client.delete(f"{base}/accounts/1299").status_code == 200
    assert client.delete(f"{base}/notes", params={
        "statement": "BS", "section": "Assets", "note_number": "20", "subnote_code": "01",
    }).status_code == 200

    # workspace export downloads and is a valid workbook
    ws = client.get(f"{base}/workspace.xlsx")
    assert ws.status_code == 200 and "spreadsheetml" in ws.headers["content-type"]
    load_workbook(BytesIO(ws.content)).close()


def test_api_invalid_account_value_is_422(pilot_client):
    client = pilot_client
    sid = client.post("/api/v1/pilot/demo").json()["session"]["id"]
    response = client.post(f"/api/v1/pilot/sessions/{sid}/accounts", json={
        "full_code": "X1", "name": "بد", "general_code": "99", "general_name": "گ",
        "opening": "not-a-number",
    })
    assert response.status_code == 422
