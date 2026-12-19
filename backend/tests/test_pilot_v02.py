"""Additive v0.2 checks; source-slice integration uses immutable source data."""

import csv
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from aram_backend.pilot_workbook import preflight_pilot_workbook
from aram_backend.pilot_workbook_v02 import HEADERS_V02, preflight_v02, split_periods

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx"


def content(book):
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def test_v01_remains_accepted_and_v02_template_valid():
    assert preflight_pilot_workbook(
        (ROOT / "samples/Aram_Pilot_Input_and_Mapping_Template_v0.1.xlsx").read_bytes()
    ).valid
    assert preflight_v02(TEMPLATE.read_bytes()).valid


def test_source_row_identity_warning_and_system_exclusion():
    book = load_workbook(TEMPLATE)
    values = [c.value for c in book["Accounts"][2]]
    fields = HEADERS_V02["Accounts"]
    values[fields.index("source_row")] = 4
    book["Accounts"].append(values)
    result = preflight_v02(content(book))
    assert result.valid
    assert any(i.code == "REPEATED_ACCOUNT" for i in result.issues)
    book["Accounts"].cell(3, fields.index("source_row") + 1, 3)
    assert not preflight_v02(content(book)).valid
    book["Accounts"].delete_rows(3)
    book["Accounts"].cell(2, fields.index("closing") + 1, "0")
    book["Accounts"].cell(2, fields.index("closing_delta") + 1, "1")
    assert not preflight_v02(content(book)).valid
    result = preflight_v02(content(book), excluded_system_accounts={"01001"})
    assert result.valid
    assert any(i.code == "EXCLUDED_SYSTEM_DELTA" for i in result.issues)


def test_two_period_staging_marks_earlier_comparative():
    book = load_workbook(TEMPLATE)
    company = [c.value for c in book["Company"][2]]
    company[2] = 1403
    book["Company"].append(company)
    periods = split_periods(content(book))
    assert [(p["fiscal_year"], p["comparative"]) for p in periods] == [(1403, True), (1404, False)]


def test_clean_mapping_and_actual_200_row_slice():
    import importlib.util

    spec = importlib.util.spec_from_file_location("cleanup", ROOT / "scripts/clean_mapping.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    scratch = ROOT / ".cache/wo-b-slice"
    scratch.mkdir(parents=True, exist_ok=True)
    cached = module.ledger_cache(ROOT / "data/source_ledgers/source_1404.xlsx", scratch)
    book = load_workbook(TEMPLATE)
    for name in ("Accounts", "Mapping", "Notes"):
        book[name].delete_rows(2, book[name].max_row)
    with cached.open() as stream:
        rows = list(__import__("itertools").islice(csv.DictReader(stream), 200))
    source_book = load_workbook(
        ROOT / "data/source_ledgers/source_1404.xlsx", read_only=True, data_only=True
    )
    sheet = source_book["Source"]
    source_headers = next(sheet.iter_rows(min_row=2, max_row=2, values_only=True))
    general_by_row = {
        n: str(values[source_headers.index("kol")])
        for n, values in enumerate(sheet.iter_rows(min_row=3, max_row=202, values_only=True), 3)
    }
    source_book.close()
    years = sorted({int(r["year"]) for r in rows})
    company = [c.value for c in book["Company"][2]]
    book["Company"].delete_rows(2, book["Company"].max_row)
    for year in years:
        values = company.copy()
        values[2] = year
        book["Company"].append(values)
    for row in rows:
        values = dict(
            company_code="SYNTHETIC",
            fiscal_year=int(row["year"]),
            general_code=general_by_row[int(row["source_row"])],
            subsidiary_code=row["حساب"],
            account_full_code=general_by_row[int(row["source_row"])] + row["حساب"],
            entry_type=row["نوع"].upper(),
            source_row=int(row["source_row"]),
            row_status="Draft",
            closing_delta="0",
        )
        for source, destination in [
            ("OPENING", "opening"),
            ("Debit", "debit"),
            ("Credit", "credit"),
            ("CLOSING", "closing"),
        ]:
            values[destination] = row[source] or "0"
        for level in range(1, 6):
            values[f"detail{level}_code"] = row[f"T{level}_CODE"]
        book["Accounts"].append([values.get(f) for f in HEADERS_V02["Accounts"]])
    with (ROOT / "data/mappings/mapping_1404_clean.csv").open() as stream:
        mapping = list(csv.DictReader(stream))
    for year in years:
        for row in mapping:
            values = dict(
                company_code="SYNTHETIC",
                fiscal_year=year,
                mapping_id="SOURCE-" + row["source_row"],
                account_full_code=row["account_code"],
                entry_type=row["entry_type"],
                note_status=row["note_status"],
                paired_with=row["paired_with"],
                note_number=row["note_number"],
                detail1_code=row["t1_code"],
                detail4_code=row["t4_code"],
            )
            book["Mapping"].append([values.get(f) for f in HEADERS_V02["Mapping"]])
    result = preflight_v02(content(book))
    assert result.valid, result.issues
    assert len(rows) == 200
    assert len(mapping) == 497


def test_invalid_zip_and_missing_company_are_rejected():
    assert not preflight_v02(b"not-an-xlsx").valid
    book = load_workbook(TEMPLATE)
    book["Company"].delete_rows(2)
    assert not preflight_v02(content(book)).valid


def test_empty_type_whitespace_and_invalid_lifecycle_are_rejected():
    for sheet, field, value in [
        ("Accounts", "entry_type", " "),
        ("Company", "status", "Forged"),
        ("Accounts", "row_status", "Forged"),
    ]:
        book = load_workbook(TEMPLATE)
        book[sheet].cell(2, HEADERS_V02[sheet].index(field) + 1, value)
        assert not preflight_v02(content(book)).valid, (sheet, field)


def test_exact_duplicate_mapping_id_and_invalid_level_rejected():
    book = load_workbook(TEMPLATE)
    book["Mapping"].append([cell.value for cell in book["Mapping"][2]])
    assert not preflight_v02(content(book)).valid
    book = load_workbook(TEMPLATE)
    book["Mapping"].cell(2, HEADERS_V02["Mapping"].index("account_level") + 1, "Unknown")
    assert not preflight_v02(content(book)).valid


def test_mapping_effects_preserve_exact_amount_and_physical_provenance():
    from aram_backend.pilot_workbook_v02 import mapping_effects

    book = load_workbook(TEMPLATE)
    headers = HEADERS_V02["Mapping"]
    book["Mapping"].cell(2, headers.index("cap_class") + 1, "")
    book["Accounts"].cell(2, HEADERS_V02["Accounts"].index("debit") + 1, "9007199254740993")
    book["Accounts"].cell(2, HEADERS_V02["Accounts"].index("closing") + 1, "9007199254740993")
    result = mapping_effects(content(book))[0]
    assert result["closing"] == "9007199254740993"
    assert result["source_row"] == 3 and result["row"] == 2
    assert result["note_number"] == "1"
    assert result["candidates"][0]["row"] == 2
    book["Mapping"].append([c.value for c in book["Mapping"][2]])
    book["Mapping"].cell(3, headers.index("mapping_id") + 1, "ANOTHER")
    result = mapping_effects(content(book))[0]
    assert result["note_status"] == "Unresolved"
    assert result["reason"] == "ambiguous_mapping"
    assert result["note_number"] is None
    assert len(result["candidates"]) == 2


def test_mapping_effects_do_not_guess_capital_class_or_change_entry_type():
    from aram_backend.pilot_workbook_v02 import mapping_effects

    result = mapping_effects(TEMPLATE.read_bytes())[0]
    assert result["reason"] == "missing_cap_discriminator"
    assert result["note_status"] == "Unresolved"
    book = load_workbook(TEMPLATE)
    book["Mapping"].cell(2, HEADERS_V02["Mapping"].index("entry_type") + 1, "E")
    result = mapping_effects(content(book))[0]
    assert result["reason"] == "unmapped_account"
    assert result["closing"] == "1"


def test_large_numeric_excel_cell_requires_exact_text():
    book = load_workbook(TEMPLATE)
    book["Accounts"].cell(2, HEADERS_V02["Accounts"].index("closing") + 1, 2**53)
    result = preflight_v02(content(book))
    assert not result.valid
    assert any(issue.code == "EXACT_AMOUNT_MUST_BE_TEXT" for issue in result.issues)


def test_missing_note_and_missing_detail_keep_attribution_unresolved():
    from aram_backend.pilot_workbook_v02 import mapping_effects

    book = load_workbook(TEMPLATE)
    book["Mapping"].cell(2, HEADERS_V02["Mapping"].index("cap_class") + 1, None).value = None
    book["Notes"].delete_rows(2)
    assert mapping_effects(content(book))[0]["reason"] == "missing_or_incompatible_note"
    book["Mapping"].cell(2, HEADERS_V02["Mapping"].index("account_level") + 1, "Detail5")
    assert mapping_effects(content(book))[0]["reason"] == "missing_detail_discriminator"
