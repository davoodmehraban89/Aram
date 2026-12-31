from dataclasses import replace
from io import BytesIO

import pytest
from openpyxl import load_workbook

from aram_backend.services import source_export
from aram_backend.services.source_export import (
    ExportContext,
    ExportIssue,
    ExportRow,
    SourceExportError,
    write_source_workbook,
)
from aram_backend.source_1404_rows import SOURCE_HEADERS


def context():
    return ExportContext("synthetic-snapshot", 1, 2, 3, 4, "a" * 64)


def base_row(closing=-1000):
    values = (
        "12", "Original note", "Original subnote", "جاری", "008161", "o", 1404,
        "07", "General", "001", "=not a formula", "01", "First", "002", "Second",
        "03", "Third", "004", "Fourth", 0, 0, 1000, -1000, closing, "Class", None,
    )
    return ExportRow(values, 11, 3, "matched", 12)


def leg(base, *, kind, entry, delta):
    values = list(base.values)
    values[0] = str(entry)
    # This fixture represents a closing-only reclassification overlay, not
    # a duplicate of the original journal turnover.
    values[19:23] = [0, 0, 0, 0]
    values[23] = delta
    values[25] = None
    return ExportRow(
        tuple(values), base.ledger_row_id, base.source_row, "matched", entry,
        kind, 51, "Synthetic reclass", "Memo 51",
    )


def test_source_has_exact_26_columns_and_paired_lineage():
    base = base_row()
    origin = leg(base, kind="transfer_origin", entry=12, delta=300)
    dest = leg(base, kind="transfer_destination", entry=13, delta=-300)
    workbook = load_workbook(BytesIO(write_source_workbook(context(), [base, origin, dest])))
    try:
        source = workbook["Source"]
        assert source.max_column == 26
        assert tuple(cell.value for cell in source[2]) == SOURCE_HEADERS
        assert source["E3"].value == "008161"
        assert source["J3"].value == "001"
        assert source["K3"].value == "=not a formula"
        assert source["K3"].data_type == "s"
        assert source["T3"].value == 0
        assert source["Z3"].value is None
        assert [source[f"X{n}"].value for n in (3, 4, 5)] == [-1000, 300, -300]
        assert source["X3"].value + source["X4"].value == -700
        assert sum(source[f"X{n}"].value for n in (3, 4, 5)) == -1000
        assert sum(source[f"V{n}"].value for n in (3, 4, 5)) == 1000
        assert [workbook["Lineage"][n][9].value for n in (2, 3, 4)] == [
            "base", "transfer_origin", "transfer_destination"
        ]
        assert [workbook["Lineage"][n][10].value for n in (3, 4)] == [51, 51]
        assert workbook["Snapshot"]["B2"].value == "synthetic-snapshot"
        assert base.values[23] == -1000
    finally:
        workbook.close()


def test_large_rials_unresolved_and_official_missing_are_not_zeroed():
    raw = replace(base_row(-9007199254740993), mapping_status="unmatched", mapping_entry_id=None)
    workbook = load_workbook(BytesIO(write_source_workbook(
        context(), [raw],
        [ExportIssue("missing_official", "Source not supplied", official_reference="Synthetic line")],
    )))
    try:
        assert workbook["Source"]["X3"].value == "-9007199254740993"
        assert workbook["Source"]["X3"].data_type == "s"
        diagnostics = workbook["Diagnostics"]
        assert diagnostics["A2"].value == "unmatched"
        assert diagnostics["D2"].value == "-9007199254740993"
        assert diagnostics["A3"].value == "missing_official"
        assert diagnostics["D3"].value is None
        assert diagnostics["E3"].value == "Synthetic line"
    finally:
        workbook.close()


def test_reject_incomplete_or_unbalanced_pairs_and_duplicate_base():
    base = base_row()
    origin = leg(base, kind="transfer_origin", entry=12, delta=300)
    dest = leg(base, kind="transfer_destination", entry=13, delta=-299)
    with pytest.raises(SourceExportError, match="incomplete"):
        write_source_workbook(context(), [base, origin])
    with pytest.raises(SourceExportError, match="do not balance"):
        write_source_workbook(context(), [base, origin, dest])
    with pytest.raises(SourceExportError, match="duplicate base"):
        write_source_workbook(context(), [base, base])


def test_reject_bad_column_count_non_exact_amount_and_unresolved_allocation():
    base = base_row()
    with pytest.raises(SourceExportError, match="26 columns"):
        write_source_workbook(context(), [replace(base, values=base.values[:-1])])
    values = list(base.values)
    values[23] = 1000.5
    with pytest.raises(SourceExportError, match="exact integer"):
        write_source_workbook(context(), [replace(base, values=tuple(values))])
    with pytest.raises(SourceExportError, match="unresolved row"):
        write_source_workbook(context(), [replace(base, mapping_status="ambiguous")])


def test_refuses_duplicated_raw_amounts_on_overlay_legs():
    base = base_row()
    origin = leg(base, kind="transfer_origin", entry=12, delta=300)
    dest = leg(base, kind="transfer_destination", entry=13, delta=-300)
    values = list(dest.values)
    values[21] = 1000
    with pytest.raises(SourceExportError, match="monetary columns"):
        write_source_workbook(context(), [base, origin, replace(dest, values=tuple(values))])


@pytest.mark.parametrize("text", ["x" * 32768, "😀" * 16384])
def test_refuses_oversized_source_text_without_truncating(text):
    row = base_row()
    values = list(row.values)
    values[10] = text
    with pytest.raises(SourceExportError, match="text exceeds Excel"):
        write_source_workbook(context(), [replace(row, values=tuple(values))])


def test_refuses_oversized_transfer_evidence_and_cleans_temp_files():
    from openpyxl.worksheet._writer import ALL_TEMP_FILES

    before = set(ALL_TEMP_FILES)
    base = base_row()
    origin = leg(base, kind="transfer_origin", entry=12, delta=300)
    with pytest.raises(SourceExportError, match="text exceeds Excel"):
        write_source_workbook(context(), [base, replace(origin, evidence="x" * 32768)])
    assert set(ALL_TEMP_FILES) == before
    with pytest.raises(SourceExportError, match="incomplete"):
        write_source_workbook(context(), [base, origin])
    assert set(ALL_TEMP_FILES) == before


def test_cleans_write_only_files_when_snapshot_metadata_is_too_long():
    from openpyxl.worksheet._writer import ALL_TEMP_FILES

    before = set(ALL_TEMP_FILES)
    with pytest.raises(SourceExportError, match="text exceeds Excel"):
        write_source_workbook(replace(context(), snapshot_id="x" * 32768), [])
    assert set(ALL_TEMP_FILES) == before



def test_diagnostics_capacity_counts_unresolved_rows_and_issues(monkeypatch):
    monkeypatch.setattr(source_export, "_MAX_DIAGNOSTIC_ROWS", 4)
    first = replace(base_row(), mapping_status="unmatched", mapping_entry_id=None)
    second = replace(first, ledger_row_id=12, source_row=4)
    issue = ExportIssue("missing_official", "Synthetic missing official")

    payload = write_source_workbook(context(), [first, second], [issue])
    workbook = load_workbook(BytesIO(payload))
    try:
        assert workbook["Diagnostics"].max_row == 4
        assert workbook["Diagnostics"]["A4"].value == "missing_official"
    finally:
        workbook.close()

    with pytest.raises(SourceExportError, match="Diagnostics exceeds Excel row capacity"):
        write_source_workbook(context(), [first, second], [issue, issue])
