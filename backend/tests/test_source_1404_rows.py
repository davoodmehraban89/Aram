import hashlib
from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook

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
                value = value.replace(
                    b'<c r="Z3" t="n"><v>9007199254740990</v></c>',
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
