import hashlib
from collections import Counter
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook

from aram_backend.source_1404_rows import (
    SOURCE_HEADERS,
    SourceLayoutError,
    iter_source_rows,
)


def workbook_bytes(*rows, headers=SOURCE_HEADERS):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Source"
    sheet.append([None] * 19 + ["=SUM(T3:T4)"])
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def data_row(year=1404, debit="9007199254740993", account="008161"):
    return (
        "10", "Note", "Subnote", "جاری", account, "o", year, "07", "General", "001",
        "Account", "01", "First", "002", "Second", "03", "Third", "004", "Fourth",
        "0", debit, "3", "9007199254740990", "9007199254740990", None,
        "9007199254740990",
    )


def test_exact_rials_and_all_26_source_columns():
    rows = list(iter_source_rows(workbook_bytes(data_row(), data_row(1403)), current_year=1404))
    assert [r.source_row for r in rows] == [3, 4]
    assert [r.year for r in rows] == [1404, 1403]
    assert rows[0].values[4] == "008161"
    assert rows[0].values[7] == "07"
    assert rows[0].values[11:19:2] == ("01", "002", "03", "004")
    assert rows[0].amounts["OPENING"] == 0
    assert rows[0].amounts["Debit"] == 9007199254740993
    assert rows[0].amounts["CLOSING"] == 9007199254740990
    assert len(rows[0].values) == 26
    assert not rows[0].issues


def test_blank_required_amount_is_reported_instead_of_zero_filled():
    values = list(data_row())
    values[19] = None
    [row] = list(iter_source_rows(workbook_bytes(tuple(values)), current_year=1404))
    assert row.amounts["OPENING"] is None
    assert any(
        issue.column == "T" and "zero is not inferred" in issue.reason
        for issue in row.issues
    )


def test_boolean_amount_cell_is_rejected_not_interpreted_as_one_rial():
    values = list(data_row(debit=1))
    values[20] = True
    [row] = list(iter_source_rows(workbook_bytes(tuple(values)), current_year=1404))
    assert row.amounts["Debit"] is None
    assert any(
        issue.column == "U" and "boolean cell" in issue.reason for issue in row.issues
    )


@pytest.mark.parametrize(
    ("index", "column"),
    [(3, "D"), (4, "E"), (5, "F"), (7, "H"), (10, "K"), (11, "L"), (17, "R")],
)
def test_boolean_identity_and_mapping_cells_are_rejected(index, column):
    values = list(data_row())
    values[index] = True
    [row] = list(iter_source_rows(workbook_bytes(tuple(values)), current_year=1404))
    assert any(
        issue.column == column and "boolean cell" in issue.reason for issue in row.issues
    )


def test_exact_integer_from_numeric_xml_not_binary_float():
    content = workbook_bytes(data_row(debit=1))
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                value = value.replace(
                    b'<c r="U3" t="n"><v>1</v></c>',
                    b'<c r="U3" t="n"><v>9007199254740993</v></c>',
                )
            new.writestr(name, value)
    [row] = list(iter_source_rows(out.getvalue(), current_year=1404))
    assert row.amounts["Debit"] == 9007199254740993


def test_numeric_code_xml_spelling_is_retained_but_identity_is_exact():
    values = list(data_row(account=8161))
    values[7] = 7
    values[11] = 1
    values[17] = 4
    content = workbook_bytes(tuple(values))
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                for cell, before, after in (
                    (b"E3", b"8161", b"8.161E+3"),
                    (b"H3", b"7", b"7.0"),
                    (b"L3", b"1", b"1.0"),
                    (b"R3", b"4", b"4E0"),
                ):
                    original = b'<c r="' + cell + b'" t="n"><v>' + before + b"</v></c>"
                    assert original in value
                    replacement = original.replace(before + b"</v>", after + b"</v>")
                    value = value.replace(original, replacement)
            new.writestr(name, value)
    [row] = list(iter_source_rows(out.getvalue(), current_year=1404))
    assert not row.issues
    assert (row.values[4], row.values[7], row.values[11], row.values[17]) == (
        "8.161E+3", "7.0", "1.0", "4E0"
    )
    assert (row.code(4), row.code(7), row.code(11), row.code(17)) == ("8161", "7", "1", "4")
    assert row.code(13) == "002"
    assert row.code(15) == "03"


def test_fractional_numeric_code_is_rejected_but_text_code_is_preserved():
    rows = list(iter_source_rows(
        workbook_bytes(data_row(account=8161.5), data_row(account="8161.5")),
        current_year=1404,
    ))
    assert any(issue.column == "E" and "integer code" in issue.reason for issue in rows[0].issues)
    assert not rows[1].issues
    assert rows[1].code(4) == "8161.5"


def test_formula_with_cached_value_is_not_trusted():
    content = workbook_bytes(data_row(debit=1))
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                value = value.replace(
                    b'<c r="U3" t="n"><v>1</v></c>',
                    b'<c r="U3" t="n"><f>9007199254740993</f><v>9007199254740993</v></c>',
                )
            new.writestr(name, value)
    [row] = list(iter_source_rows(out.getvalue(), current_year=1404))
    assert row.amounts["Debit"] is None
    assert any(issue.column == "U" and "formula" in issue.reason for issue in row.issues)


def test_formula_in_optional_statement_balance_is_preserved_but_cache_is_not_trusted():
    content = workbook_bytes(data_row(debit=1))
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                original = b'<c r="Z3" t="inlineStr"><is><t>9007199254740990</t></is></c>'
                assert original in value
                value = value.replace(
                    original,
                    b'<c r="Z3" t="n"><f>SUM(T3:T4)</f><v>9007199254740990</v></c>',
                )
            new.writestr(name, value)
    [row] = list(iter_source_rows(out.getvalue(), current_year=1404))
    assert not row.issues
    assert row.amounts["مانده صورت مالی"] is None
    assert row.values[25] == "#FORMULA"
    assert [(cell.column, cell.formula, cell.cached_value) for cell in row.formula_cells] == [
        ("Z", "SUM(T3:T4)", "9007199254740990")
    ]


def test_bad_row_is_retained_and_not_silently_zeroed():
    rows = list(
        iter_source_rows(
            workbook_bytes(data_row(1402, "12.5", ""), data_row()),
            current_year=1404,
        )
    )
    assert len(rows) == 2
    assert rows[0].source_row == 3
    assert rows[0].amounts["Debit"] is None
    assert {issue.column for issue in rows[0].issues} == {"E", "G", "U"}
    assert not rows[1].issues


def test_reordered_columns_refused():
    headers = list(SOURCE_HEADERS)
    headers[4], headers[5] = headers[5], headers[4]
    with pytest.raises(SourceLayoutError, match="Source!E2"):
        list(iter_source_rows(workbook_bytes(data_row(), headers=headers), current_year=1404))


def test_unlabelled_extension_cells_are_preserved_without_widening_four_detail_layout():
    [row] = list(
        iter_source_rows(
            workbook_bytes(data_row() + ("unlabelled AA value", "unlabelled AB value")),
            current_year=1404,
        )
    )
    assert len(row.values) == 26
    assert [(cell.column, cell.value, cell.formula) for cell in row.extra_cells] == [
        ("AA", "unlabelled AA value", None),
        ("AB", "unlabelled AB value", None),
    ]


def test_unexpected_extension_header_is_rejected():
    with pytest.raises(SourceLayoutError, match="Source!AA2"):
        list(
            iter_source_rows(
                workbook_bytes(data_row(), headers=SOURCE_HEADERS + ("UNEXPECTED",)),
                current_year=1404,
            )
        )


@pytest.mark.source_t1
def test_original_1404_source_physical_period_counts_and_exact_skips():
    path = Path(__file__).resolve().parents[2] / "data/source_ledgers/source_1404.xlsx"
    content = path.read_bytes()
    assert hashlib.sha256(content).hexdigest() == (
        "5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044"  # pragma: allowlist secret
    )
    counts = Counter()
    valid_counts = Counter()
    skipped_rows = {}
    skipped_by_year = Counter()
    previous = 2
    extension_cells = []
    formula_counts = Counter()
    formula_columns = set()
    for row in iter_source_rows(content, current_year=1404):
        assert row.source_row > previous
        assert len(row.values) == 26
        previous = row.source_row
        counts[row.year] += 1
        formula_counts[row.year] += len(row.formula_cells)
        formula_columns.update(cell.column for cell in row.formula_cells)
        if row.issues:
            skipped_by_year[row.year] += 1
            skipped_rows[row.source_row] = [
                (issue.column, issue.reason) for issue in row.issues
            ]
        else:
            valid_counts[row.year] += 1
        extension_cells.extend(
            (row.source_row, cell.column, cell.value, cell.formula)
            for cell in row.extra_cells
        )
    assert counts == {1404: 131282, 1403: 121616}
    assert valid_counts == {1404: 131229, 1403: 121576}
    assert formula_counts == counts
    assert formula_columns == {"Z"}
    assert skipped_by_year == {1404: 53, 1403: 40}
    expected_skipped_rows = (
        set(range(3, 41))
        | {16114, 16115}
        | set(range(121619, 121663))
        | {121665, 121666, 121667, 121669, 121670}
        | {137931, 137932, 157241, 207127}
    )
    assert set(skipped_rows) == expected_skipped_rows
    column_issue_counts = Counter(
        column for issues in skipped_rows.values() for column, _ in issues
    )
    assert column_issue_counts == Counter({"K": 4, "T": 88, "U": 93, "V": 89, "X": 86})
    assert any(row == 122561 and column == "AA" for row, column, _, _ in extension_cells)
    assert extension_cells, "non-contract cells must remain available as raw metadata"


@pytest.mark.source_t1
def test_independent_openpyxl_scan_of_original_workbooks():
    """Separate physical-cell oracle for counts, blanks and row coordinates."""
    root = Path(__file__).resolve().parents[2]
    ledger_path = root / "data/source_ledgers/source_1404.xlsx"
    mapping_path = root / "data/mappings/mapping_1404.xlsx"
    mapping_book = load_workbook(mapping_path, read_only=True, data_only=False)
    try:
        mapping_sheet = mapping_book["Data"]
        headers = next(mapping_sheet.iter_rows(min_row=1, max_row=1, max_col=12, values_only=True))
        na_cells = [
            f"I{number}"
            for number, row in enumerate(
                mapping_sheet.iter_rows(min_row=2, max_col=12, values_only=True), 2
            )
            if row[8] == "#N/A"
        ]
        print("Independent mapping headers:", headers)
        print("Independent missing subnote coordinates:", na_cells)
        assert na_cells == ["I175", "I200", "I288", "I294", "I307", "I340", "I429"]
    finally:
        mapping_book.close()

    workbook = load_workbook(ledger_path, read_only=True, data_only=False, keep_links=False)
    counts = Counter()
    rejected = Counter()
    issue_columns = Counter()
    rejected_rows = set()
    try:
        sheet = workbook["Source"]
        for number, values in enumerate(
            sheet.iter_rows(min_row=3, max_col=26, values_only=True), 3
        ):
            if all(value is None or value == "" for value in values):
                continue
            period = int(values[6])
            counts[period] += 1
            bad = set()
            for index in (4, 5, 7, 10):
                value = values[index]
                if value is None or not str(value).strip() or str(value).startswith("#"):
                    bad.add(chr(65 + index))
            for index in (19, 20, 21, 22, 23):
                value = values[index]
                if value is None or str(value).strip() == "":
                    if index != 22:
                        bad.add(chr(65 + index))
                    continue
                try:
                    amount = Decimal(str(value))
                    if not amount.is_finite() or amount != amount.to_integral_value():
                        bad.add(chr(65 + index))
                except (InvalidOperation, ValueError):
                    bad.add(chr(65 + index))
            if bad:
                rejected[period] += 1
                rejected_rows.add(number)
                issue_columns.update(bad)
    finally:
        workbook.close()

    assert counts == {1404: 131282, 1403: 121616}
    assert rejected == {1404: 53, 1403: 40}
    assert issue_columns == {"K": 4, "T": 88, "U": 93, "V": 89, "X": 86}
    actual = {
        row.source_row
        for row in iter_source_rows(ledger_path.read_bytes(), current_year=1404)
        if row.issues
    }
    assert actual == rejected_rows
    print("Independent period row counts:", dict(counts))
    print("Independent valid period rows:", {year: counts[year] - rejected[year] for year in counts})
    print("Independent rejected row counts:", dict(rejected))
