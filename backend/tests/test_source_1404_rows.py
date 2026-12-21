from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook

from aram_backend.source_1404_rows import SOURCE_HEADERS, SourceLayoutError, iter_source_rows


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
        None, debit, "3", "9007199254740990", "9007199254740990", None,
        "9007199254740990",
    )


def test_exact_rials_and_all_26_source_columns():
    rows = list(iter_source_rows(workbook_bytes(data_row(), data_row(1403)), current_year=1404))
    assert [r.source_row for r in rows] == [3, 4]
    assert [r.year for r in rows] == [1404, 1403]
    assert rows[0].values[4] == "008161"
    assert rows[0].values[7] == "07"
    assert rows[0].values[11:19:2] == ("01", "002", "03", "004")
    assert rows[0].amounts["OPENING"] is None
    assert rows[0].amounts["Debit"] == 9007199254740993
    assert rows[0].amounts["CLOSING"] == 9007199254740990
    assert len(rows[0].values) == 26
    assert not rows[0].issues


def test_exact_integer_from_numeric_xml_not_binary_float():
    content = workbook_bytes(data_row(debit=1))
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                value = value.replace(b'<c r="U3" t="n"><v>1</v></c>', b'<c r="U3" t="n"><v>9007199254740993</v></c>')
            new.writestr(name, value)
    [row] = list(iter_source_rows(out.getvalue(), current_year=1404))
    assert row.amounts["Debit"] == 9007199254740993


def test_bad_row_is_retained_and_not_silently_zeroed():
    rows = list(iter_source_rows(workbook_bytes(data_row(1402, "12.5", ""), data_row()), current_year=1404))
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


def test_source_sheet_is_resolved_by_relationship_not_sheet_one():
    workbook = Workbook()
    workbook.active.title = "Cover"
    sheet = workbook.create_sheet("Source")
    sheet.append(["metadata"])
    sheet.append(SOURCE_HEADERS)
    sheet.append(data_row())
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    [row] = list(iter_source_rows(stream.getvalue(), current_year=1404))
    assert row.values[4] == "008161"
    assert row.amounts["Debit"] == 9007199254740993


def test_shared_strings_keep_leading_zero_codes():
    content = workbook_bytes(data_row())
    out = BytesIO()
    with ZipFile(BytesIO(content)) as old, ZipFile(out, "w") as new:
        for name in old.namelist():
            value = old.read(name)
            if name == "xl/_rels/workbook.xml.rels":
                value = value.replace(b"</Relationships>", b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
            elif name == "xl/worksheets/sheet1.xml":
                value = value.replace(b'<c r="E3" t="inlineStr"><is><t>008161</t></is></c>', b'<c r="E3" t="s"><v>0</v></c>')
            new.writestr(name, value)
        new.writestr("xl/sharedStrings.xml", b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>008161</t></si></sst>')
    [row] = list(iter_source_rows(out.getvalue(), current_year=1404))
    assert row.values[4] == "008161"


def test_t5_code_extension_is_preserved_without_expanding_four_detail_projection():
    headers = SOURCE_HEADERS + ("T5_CODE",)
    [row] = list(
        iter_source_rows(
            workbook_bytes(data_row() + ("0005",), headers=headers),
            current_year=1404,
        )
    )
    assert len(row.values) == 26
    assert row.t5_code == "0005"


def test_original_1404_source_labels_populated_aa_column_as_t5_code():
    path = Path(__file__).resolve().parents[2] / "data/source_ledgers/source_1404.xlsx"
    workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = workbook["Source"]
        headers = next(sheet.iter_rows(min_row=2, max_row=2, values_only=True))
        assert headers[26] == "T5_CODE", f"unexpected AA2 header: {headers[26]!r}"
        target = next(
            sheet.iter_rows(min_row=122561, max_row=122561, values_only=True)
        )
        assert target[26] is not None, "AA122561 must remain represented as source metadata"
    finally:
        workbook.close()


def test_rejects_nonempty_cells_after_the_declared_t5_extension():
    headers = SOURCE_HEADERS + ("T5_CODE", "UNEXPECTED")
    with pytest.raises(SourceLayoutError, match="Source!AB3"):
        list(
            iter_source_rows(
                workbook_bytes(data_row() + ("0005", "must-not-be-dropped"), headers=headers),
                current_year=1404,
            )
        )


def test_rejects_t5_values_without_the_named_extension_header():
    with pytest.raises(SourceLayoutError, match="Source!AA"):
        list(
            iter_source_rows(
                workbook_bytes(data_row() + ("0005",)),
                current_year=1404,
            )
        )


def test_original_1404_source_physical_period_counts():
    path = Path(__file__).resolve().parents[2] / "data/source_ledgers/source_1404.xlsx"
    counts = Counter()
    previous = 2
    extension_row_seen = False
    for row in iter_source_rows(path.read_bytes(), current_year=1404):
        assert row.source_row > previous
        assert len(row.values) == 26
        previous = row.source_row
        counts[row.year] += 1
        if row.source_row == 122561:
            assert row.t5_code is not None
            extension_row_seen = True
    assert extension_row_seen
    assert counts == {1404: 131282, 1403: 121616}
