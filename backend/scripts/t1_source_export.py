"""Independent fresh-checkout T1 for exact Source XLSX serialization.

Uses synthetic rows only. Reopens the generated workbook and independently checks
the 26-column contract, literal text safety, exact-rial storage, transfer pairing,
and diagnostic preservation.
"""

from __future__ import annotations

from dataclasses import replace
from io import BytesIO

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


def _context() -> ExportContext:
    return ExportContext("synthetic-t1-snapshot", 1404, 17, 9, 5, "a" * 64)


def _base_row(closing: int = -1000) -> ExportRow:
    values = (
        "12",
        "Original note",
        "Original subnote",
        "جاری",
        "008161",
        "o",
        1404,
        "07",
        "General",
        "001",
        "=literal-not-formula",
        "01",
        "First",
        "002",
        "Second",
        "03",
        "Third",
        "004",
        "Fourth",
        0,
        0,
        1000,
        -1000,
        closing,
        "Class",
        None,
    )
    return ExportRow(values, 11, 3, "matched", 12)


def _leg(base: ExportRow, *, kind: str, entry_id: int, delta: int) -> ExportRow:
    values = list(base.values)
    values[0] = str(entry_id)
    values[19:23] = [0, 0, 0, 0]
    values[23] = delta
    values[25] = None
    return ExportRow(
        tuple(values),
        base.ledger_row_id,
        base.source_row,
        "matched",
        entry_id,
        kind,  # type: ignore[arg-type]
        51,
        "Synthetic reclassification",
        "Synthetic evidence 51",
    )


def _expect_error(rows: list[ExportRow], expected: str) -> None:
    try:
        write_source_workbook(_context(), rows)
    except SourceExportError as exc:
        assert expected in str(exc), str(exc)
    else:
        raise AssertionError(f"expected SourceExportError containing {expected!r}")


def _check_diagnostics_capacity() -> None:
    first = replace(
        _base_row(), mapping_status="unmatched", mapping_entry_id=None
    )
    second = replace(first, ledger_row_id=12, source_row=4)
    issue = ExportIssue("missing_official", "Synthetic missing official")
    old_limit = source_export._MAX_DIAGNOSTIC_ROWS
    source_export._MAX_DIAGNOSTIC_ROWS = 4
    try:
        payload = write_source_workbook(_context(), [first, second], [issue])
        workbook = load_workbook(BytesIO(payload), data_only=False)
        try:
            assert workbook["Diagnostics"].max_row == 4
            assert workbook["Diagnostics"]["A4"].value == "missing_official"
        finally:
            workbook.close()
        try:
            write_source_workbook(
                _context(), [first, second], [issue, issue]
            )
        except SourceExportError as exc:
            assert "Diagnostics exceeds Excel row capacity" in str(exc)
        else:
            raise AssertionError("Diagnostics row overflow was not rejected")
    finally:
        source_export._MAX_DIAGNOSTIC_ROWS = old_limit


def main() -> None:
    base = _base_row()
    origin = _leg(base, kind="transfer_origin", entry_id=12, delta=300)
    destination = _leg(base, kind="transfer_destination", entry_id=13, delta=-300)
    payload = write_source_workbook(_context(), [base, origin, destination])
    workbook = load_workbook(BytesIO(payload), data_only=False)
    try:
        source = workbook["Source"]
        assert source.max_column == 26
        assert tuple(cell.value for cell in source[2]) == SOURCE_HEADERS
        assert source["E3"].value == "008161"
        assert source["J3"].value == "001"
        assert source["K3"].value == "=literal-not-formula"
        assert source["K3"].data_type == "s"
        assert [source[f"X{row}"].value for row in (3, 4, 5)] == [-1000, 300, -300]
        assert sum(source[f"X{row}"].value for row in (3, 4, 5)) == -1000
        assert sum(source[f"V{row}"].value for row in (3, 4, 5)) == 1000

        lineage = workbook["Lineage"]
        assert [lineage[f"J{row}"].value for row in (2, 3, 4)] == [
            "base",
            "transfer_origin",
            "transfer_destination",
        ]
        assert [lineage[f"K{row}"].value for row in (3, 4)] == [51, 51]
        assert [lineage[f"I{row}"].value for row in (3, 4)] == [12, 13]
        assert workbook["Snapshot"]["B2"].value == "synthetic-t1-snapshot"
        assert base.values[23] == -1000
    finally:
        workbook.close()

    large = replace(
        _base_row(-9007199254740993),
        mapping_status="unmatched",
        mapping_entry_id=None,
    )
    diagnostics_payload = write_source_workbook(
        _context(),
        [large],
        [
            ExportIssue(
                "missing_official",
                "Source not supplied",
                official_reference="Synthetic official line",
            )
        ],
    )
    diagnostics_book = load_workbook(BytesIO(diagnostics_payload), data_only=False)
    try:
        assert diagnostics_book["Source"]["X3"].value == "-9007199254740993"
        assert diagnostics_book["Source"]["X3"].data_type == "s"
        diagnostics = diagnostics_book["Diagnostics"]
        assert diagnostics["A2"].value == "unmatched"
        assert diagnostics["D2"].value == "-9007199254740993"
        assert diagnostics["A3"].value == "missing_official"
        assert diagnostics["D3"].value is None
        assert diagnostics["E3"].value == "Synthetic official line"
    finally:
        diagnostics_book.close()

    _expect_error([base, origin], "incomplete")
    unbalanced = _leg(base, kind="transfer_destination", entry_id=13, delta=-299)
    _expect_error([base, origin, unbalanced], "do not balance")
    _expect_error([base, base], "duplicate base")
    _check_diagnostics_capacity()
    print(
        "PASS: independent Source XLSX T1; exact 26-column header; literal text; "
        "large rial text preservation; paired 700/300 overlay conservation; "
        "disjoint lineage; unresolved and official-missing diagnostics; Diagnostics row-capacity guard; "
        "incomplete, unbalanced and duplicate rows rejected"
    )


if __name__ == "__main__":
    main()
