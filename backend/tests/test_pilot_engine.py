from __future__ import annotations

from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

from aram_backend.pilot_engine import (
    PilotModelError,
    build_report,
    export_report_workbook,
    parse_pilot_model,
)
from test_pilot_workbook import workbook_bytes


def account_row(code, name, closing, *, debit=0, credit=0, source_row=2):
    opening = closing - debit + credit
    return (
        "C1", 1404, code, "کل", None, None, None, None, None, None, None,
        None, None, None, code, name, opening, debit, credit, closing,
        source_row, "Draft", 0,
    )


def note_row(statement, section, number, title):
    return ("C1", 1404, statement, section, number, title, None, None)


def mapping_row(mid, code, statement, section, number, *, approval="Approved"):
    reviewed = approval in {"Reviewed", "Approved"}
    return (
        mid, "C1", 1404, code, "General", code, None, None, None, None, None,
        statement, section, number, None, 1, approval,
        "tester" if reviewed else None, "2026-12-03" if reviewed else None,
        "test", None, "Valid" if approval == "Approved" else "Pending",
    )


BALANCED_NOTES = [
    note_row("BS", "Assets", "01", "نقد"),
    note_row("BS", "Liabilities", "02", "پرداختنی"),
    note_row("BS", "Equity", "03", "سرمایه"),
    note_row("IS", "Revenue", "04", "فروش"),
    note_row("IS", "Expenses", "05", "هزینه"),
]
BALANCED_ACCOUNTS = [
    account_row("10", "نقد", 100, debit=150, credit=50, source_row=10),
    account_row("20", "پرداختنی", -60, credit=60, source_row=11),
    account_row("30", "سرمایه", -30, credit=30, source_row=12),
    account_row("40", "فروش", -20, credit=20, source_row=13),
    account_row("50", "هزینه", 10, debit=10, source_row=14),
]
BALANCED_MAPPINGS = [
    mapping_row("M1", "10", "BS", "Assets", "01"),
    mapping_row("M2", "20", "BS", "Liabilities", "02"),
    mapping_row("M3", "30", "BS", "Equity", "03"),
    mapping_row("M4", "40", "IS", "Revenue", "04"),
    mapping_row("M5", "50", "IS", "Expenses", "05"),
]


def balanced_rows():
    return {
        "Company": [("C1", "شرکت آزمون", 1404, "IRR", "rial", "tester", "Draft")],
        "Accounts": list(BALANCED_ACCOUNTS),
        "Notes": list(BALANCED_NOTES),
        "Mapping": list(BALANCED_MAPPINGS),
    }


def build_balanced_workbook() -> bytes:
    return workbook_bytes(balanced_rows())


def test_balanced_workbook_produces_complete_approved_report():
    model = parse_pilot_model(build_balanced_workbook())
    report = build_report(model, model.mappings)
    assert report["status"] == {
        "label": "COMPLETE_APPROVED", "complete": True, "all_mappings_approved": True,
    }
    assert report["totals"]["assets"] == "100"
    assert report["totals"]["liabilities"] == "60"
    assert report["totals"]["equity"] == "30"
    assert report["totals"]["liabilities_and_equity"] == "90"
    assert report["totals"]["profit"] == "10"
    assert all(check["passed"] for check in report["checks"])
    assert report["exceptions"] == []
    assets = report["statements"]["BS"]["sections"][0]
    assert assets["total"] == "100"
    line = assets["lines"][0]
    assert line["accounts"][0]["source_row"] == 10
    assert line["accounts"][0]["display"] == "100"


def test_unmapped_account_blocks_completeness_and_enters_queue():
    rows = balanced_rows()
    rows["Mapping"] = rows["Mapping"][:-1]  # expense account unmapped
    model = parse_pilot_model(workbook_bytes(rows))
    report = build_report(model, model.mappings)
    assert report["status"]["label"] == "INCOMPLETE"
    assert [e["code"] for e in report["exceptions"]] == ["UNMAPPED_ACCOUNT"]
    assert report["exceptions"][0]["account_code"] == "50"
    failed = {c["code"] for c in report["checks"] if not c["passed"]}
    assert failed == {"FULL_COVERAGE", "ACCOUNTING_EQUATION"}


def test_deferred_cf_and_eq_targets_are_reported_not_rendered():
    rows = balanced_rows()
    rows["Notes"].append(note_row("CF", "Operating", "06", "جریان نقدی"))
    rows["Mapping"][4] = mapping_row("M5", "50", "CF", "Operating", "06")
    model = parse_pilot_model(workbook_bytes(rows))
    report = build_report(model, model.mappings)
    assert report["status"]["label"] == "INCOMPLETE"
    assert report["exceptions"][0]["code"] == "DEFERRED_STATEMENT"
    assert set(report["statements"]) == {"BS", "IS"}


def test_unknown_section_fails_closed_instead_of_guessing():
    rows = balanced_rows()
    rows["Notes"].append(note_row("BS", "Mystery", "06", "بخش ناشناخته"))
    rows["Mapping"][0] = mapping_row("M1", "10", "BS", "Mystery", "06")
    model = parse_pilot_model(workbook_bytes(rows))
    report = build_report(model, model.mappings)
    assert report["exceptions"][0]["code"] == "UNSUPPORTED_SECTION"
    assert report["statements"]["BS"]["sections"][0]["total"] == "0"


def test_conflicting_mappings_are_excluded_until_explicit_resolution():
    rows = balanced_rows()
    rows["Notes"].append(note_row("BS", "Assets", "06", "مقصد دوم"))
    rows["Mapping"].append(mapping_row("M6", "10", "BS", "Assets", "06"))
    model = parse_pilot_model(workbook_bytes(rows))
    assert "10" in model.conflicts and "10" not in model.mappings
    report = build_report(model, model.mappings)
    assert report["exceptions"][0]["code"] == "MAPPING_CONFLICT"

    # An explicit workbench mapping resolves the conflict, with provenance.
    from aram_backend.pilot_engine import MappingEntry
    resolved = dict(model.mappings)
    resolved["10"] = MappingEntry(
        "10", "BS", "Assets", "01", "", "Draft", "", "workbench", "WB-1"
    )
    report = build_report(model, resolved)
    assert all(e["code"] != "MAPPING_CONFLICT" for e in report["exceptions"])
    assert report["statements"]["BS"]["sections"][0]["total"] == "100"


def test_identical_duplicate_mappings_are_deduplicated():
    rows = balanced_rows()
    rows["Mapping"].append(mapping_row("M6", "10", "BS", "Assets", "01"))
    model = parse_pilot_model(workbook_bytes(rows))
    assert not model.conflicts
    report = build_report(model, model.mappings)
    assert report["coverage"]["mapped_accounts"] == 5
    assert report["status"]["complete"]


def test_draft_mappings_keep_output_in_draft_state():
    rows = balanced_rows()
    rows["Mapping"][0] = mapping_row("M1", "10", "BS", "Assets", "01", approval="Draft")
    model = parse_pilot_model(workbook_bytes(rows))
    report = build_report(model, model.mappings)
    assert report["status"] == {
        "label": "COMPLETE_DRAFT", "complete": True, "all_mappings_approved": False,
    }


def test_decimal_precision_is_preserved_as_exact_strings():
    rows = balanced_rows()
    rows["Accounts"] = [
        account_row("10", "نقد", Decimal("10.10")),
        account_row("20", "پرداختنی", Decimal("-6.06")),
        account_row("30", "سرمایه", Decimal("-3.03")),
        account_row("40", "فروش", Decimal("-2.02")),
        account_row("50", "هزینه", Decimal("1.01")),
    ]
    model = parse_pilot_model(workbook_bytes(rows))
    report = build_report(model, model.mappings)
    # Excel numeric storage drops trailing zeros (10.10 -> 10.1) but the
    # decimal value itself must survive exactly, with no float drift.
    assert report["totals"]["assets"] == "10.1"
    assert report["totals"]["profit"] == "1.01"
    assert report["totals"]["liabilities_and_equity"] == "9.09"
    assert report["status"]["complete"]


def test_invalid_workbook_raises_typed_error_with_issues():
    rows = balanced_rows()
    broken = list(rows["Accounts"][0])
    broken[19] = 999  # closing no longer ties
    rows["Accounts"][0] = tuple(broken)
    with pytest.raises(PilotModelError) as exc:
        parse_pilot_model(workbook_bytes(rows))
    assert any(i.code == "NON_ZERO_CLOSING_DELTA" for i in exc.value.issues)


def test_multiple_companies_are_rejected_explicitly():
    rows = balanced_rows()
    rows["Company"].append(("C2", "شرکت دوم", 1404, "IRR", "rial", "t", "Draft"))
    with pytest.raises(PilotModelError) as exc:
        parse_pilot_model(workbook_bytes(rows))
    assert exc.value.issues[0].code == "WORKBENCH_SINGLE_COMPANY_REQUIRED"


def test_empty_accounts_never_report_complete():
    rows = balanced_rows()
    rows["Accounts"] = []
    rows["Mapping"] = []
    model = parse_pilot_model(workbook_bytes(rows))
    report = build_report(model, model.mappings)
    assert report["status"]["label"] == "INCOMPLETE"
    assert not report["checks"][0]["passed"]


def test_report_is_deterministic():
    data = build_balanced_workbook()
    first = build_report(parse_pilot_model(data), parse_pilot_model(data).mappings)
    second = build_report(parse_pilot_model(data), parse_pilot_model(data).mappings)
    assert first == second


def test_export_contains_all_sheets_and_exact_provenance():
    model = parse_pilot_model(build_balanced_workbook())
    report = build_report(model, model.mappings)
    trail = [{"at": "2026-12-03T00:00:00+00:00", "actor": "tester", "account_code": "10",
              "action": "set_mapping", "before": "(بدون نگاشت)", "after": "BS/Assets/01"}]
    data = export_report_workbook(model, model.mappings, report, trail, "upload")
    book = load_workbook(BytesIO(data))
    assert book.sheetnames == [
        "Info", "Checks", "BalanceSheet", "IncomeStatement",
        "Coverage", "Exceptions", "AuditTrail",
    ]
    info = {row[0]: row[1] for row in book["Info"].iter_rows(min_row=2, values_only=True)}
    assert info["source_sha256"] == model.source_sha256
    assert info["status"] == "COMPLETE_APPROVED"
    amounts = [row[4] for row in book["BalanceSheet"].iter_rows(min_row=2, values_only=True)
               if row[0] == "note"]
    assert 100.0 in amounts
    assert book["Coverage"].max_row == 6  # header + 5 accounts
    assert book["AuditTrail"].max_row == 2
    book.close()


def test_engine_never_writes_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    model = parse_pilot_model(build_balanced_workbook())
    report = build_report(model, model.mappings)
    export_report_workbook(model, model.mappings, report, [], "demo")
    assert list(tmp_path.iterdir()) == []
