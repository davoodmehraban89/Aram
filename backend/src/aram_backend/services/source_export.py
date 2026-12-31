"""Pure 26-column Source XLSX serialization with explicit provenance.

The caller supplies rows from a single immutable Source snapshot. This module
does not calculate statement values, infer missing mappings, or read the DB.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.worksheet._writer import ALL_TEMP_FILES

from aram_backend.source_1404_rows import SOURCE_HEADERS

CellValue = str | int | None
RowKind = Literal["base", "transfer_origin", "transfer_destination"]
_MONEY = frozenset({19, 20, 21, 22, 23, 25})
_EXCEL_EXACT_MAX = 999_999_999_999_999
_MAX_ROWS = 1_048_576
_MAX_DIAGNOSTIC_ROWS = 1_048_576


class SourceExportError(ValueError):
    """The supplied snapshot cannot be represented without losing evidence."""


@dataclass(frozen=True)
class ExportContext:
    snapshot_id: str
    year_id: int
    ledger_source_version_id: int
    mapping_version_id: int
    source_document_id: int
    file_sha256: str


@dataclass(frozen=True)
class ExportRow:
    values: tuple[CellValue, ...]
    ledger_row_id: int
    source_row: int
    mapping_status: str
    mapping_entry_id: int | None
    kind: RowKind = "base"
    transfer_id: int | None = None
    reason: str = ""
    evidence: str = ""


@dataclass(frozen=True)
class ExportIssue:
    code: str
    reason: str
    source_row: int | None = None
    amount_rial: int | None = None
    official_reference: str = ""


def _positive_id(value: int) -> bool:
    return type(value) is int and value > 0


def _cell(sheet: Any, value: CellValue) -> Any:
    # Excel's numeric storage cannot preserve >15 decimal digits reliably.
    # Such exact integers and all text/code fields are emitted as literal text.
    if type(value) is int and abs(value) > _EXCEL_EXACT_MAX:
        value = str(value)
    if isinstance(value, str):
        if (
            len(value) > 32767
            or len(value.encode("utf-16-le", errors="surrogatepass")) // 2 > 32767
        ):
            raise SourceExportError("text exceeds Excel cell capacity")
        cell = WriteOnlyCell(sheet, value=value)
        cell.data_type = "s"  # Never turn an imported text value into an Excel formula.
        cell.number_format = "@"
        return cell
    return value


def _append(sheet: Any, values: Iterable[CellValue]) -> None:
    sheet.append([_cell(sheet, value) for value in values])


def _validate_row(row: ExportRow) -> None:
    if len(row.values) != len(SOURCE_HEADERS):
        raise SourceExportError("Source row must contain exactly 26 columns")
    if not _positive_id(row.ledger_row_id) or not _positive_id(row.source_row):
        raise SourceExportError("missing source row identity")
    for index, value in enumerate(row.values):
        if index in _MONEY:
            if value is not None and type(value) is not int:
                raise SourceExportError("money cells require exact integer rials or blank")
        elif value is not None and not isinstance(value, str):
            if index != 6 or type(value) is not int:
                raise SourceExportError("source text/code cell must remain text")
    if row.kind not in {"base", "transfer_origin", "transfer_destination"}:
        raise SourceExportError("invalid row kind")
    if row.mapping_status not in {"matched", "incomplete", "unmatched", "ambiguous"}:
        raise SourceExportError("invalid mapping status")
    if row.mapping_status == "matched":
        if row.mapping_entry_id is None or not _positive_id(row.mapping_entry_id):
            raise SourceExportError("matched row has no stable destination")
    elif row.mapping_entry_id is not None:
        raise SourceExportError("unresolved row cannot have an allocated destination")
    if row.kind == "base":
        if row.transfer_id is not None:
            raise SourceExportError("base row cannot carry a transfer id")
    elif (
        row.transfer_id is None
        or not _positive_id(row.transfer_id)
        or row.mapping_status != "matched"
        or not row.reason.strip()
        or not row.evidence.strip()
    ):
        raise SourceExportError("transfer row requires stable identity, reason and evidence")


def write_source_workbook(
    context: ExportContext,
    rows: Iterable[ExportRow],
    issues: Iterable[ExportIssue] = (),
) -> bytes:
    """Write Source!A:Z, plus separate lineage, diagnostics and snapshot identity.

    No formula cache or blank amount is converted into zero. Incomplete and
    ambiguous rows remain visible but have no allocated destination identity.
    """
    if not context.snapshot_id.strip() or not all(
        _positive_id(value)
        for value in (
            context.year_id,
            context.ledger_source_version_id,
            context.mapping_version_id,
            context.source_document_id,
        )
    ):
        raise SourceExportError("invalid Source snapshot identity")
    if not re.fullmatch(r"[a-f0-9]{64}", context.file_sha256):
        raise SourceExportError("invalid original file SHA-256")

    book = Workbook(write_only=True)
    try:
        source = book.create_sheet("Source")
        lineage = book.create_sheet("Lineage")
        diagnostics = book.create_sheet("Diagnostics")
        metadata = book.create_sheet("Snapshot")
        # The canonical 1404 header occupies row 2. Row 1 is reserved; no
        # untrusted imported total formula is copied or recalculated here.
        _append(source, [None])
        _append(source, SOURCE_HEADERS)
        _append(
            lineage,
            (
                "source_export_row",
                "ledger_row_id",
                "source_document_id",
                "original_sheet",
                "original_row",
                "ledger_source_version_id",
                "mapping_version_id",
                "mapping_status",
                "mapping_entry_id",
                "row_kind",
                "transfer_id",
                "reason",
                "evidence",
            ),
        )
        _append(
            diagnostics,
            ("code", "reason", "original_row", "amount_rial", "official_reference"),
        )
        diagnostics_row_count = 1

        def append_diagnostic(values: Iterable[str | int | None]) -> None:
            nonlocal diagnostics_row_count
            if diagnostics_row_count >= _MAX_DIAGNOSTIC_ROWS:
                raise SourceExportError("Diagnostics exceeds Excel row capacity")
            _append(diagnostics, values)
            diagnostics_row_count += 1

        _append(metadata, ("key", "value"))
        for key, value in (
            ("snapshot_id", context.snapshot_id),
            ("year_id", context.year_id),
            ("ledger_source_version_id", context.ledger_source_version_id),
            ("mapping_version_id", context.mapping_version_id),
            ("source_document_id", context.source_document_id),
            ("original_file_sha256", context.file_sha256),
            ("exact_rial_storage", "Integers exceeding 15 decimal digits are stored as text."),
            (
                "formula_policy",
                "Source strings are literal; untrusted formula caches are not used.",
            ),
        ):
            _append(metadata, (key, value))

        base_rows: dict[int, tuple[int, int | None]] = {}
        pairs: dict[int, list[ExportRow]] = {}
        for index, row in enumerate(rows, start=3):
            if index > _MAX_ROWS:
                raise SourceExportError("Source exceeds Excel row capacity")
            _validate_row(row)
            if row.kind == "base":
                if row.ledger_row_id in base_rows:
                    raise SourceExportError("duplicate base ledger row")
                base_rows[row.ledger_row_id] = (row.source_row, row.mapping_entry_id)
                if row.mapping_status != "matched":
                    closing = row.values[23]
                    append_diagnostic(
                        (
                            row.mapping_status,
                            "Unresolved source row; no destination allocated.",
                            row.source_row,
                            closing,
                            "",
                        )
                    )
            else:
                assert row.transfer_id is not None
                pair = pairs.setdefault(row.transfer_id, [])
                if len(pair) == 2:
                    raise SourceExportError("transfer has more than two legs")
                pair.append(row)
            _append(source, row.values)
            _append(
                lineage,
                (
                    index,
                    row.ledger_row_id,
                    context.source_document_id,
                    "Source",
                    row.source_row,
                    context.ledger_source_version_id,
                    context.mapping_version_id,
                    row.mapping_status,
                    row.mapping_entry_id,
                    row.kind,
                    row.transfer_id,
                    row.reason,
                    row.evidence,
                ),
            )

        for pair in pairs.values():
            if len(pair) != 2 or {row.kind for row in pair} != {
                "transfer_origin",
                "transfer_destination",
            }:
                raise SourceExportError("transfer pair is incomplete")
            origin = next(row for row in pair if row.kind == "transfer_origin")
            destination = next(row for row in pair if row.kind == "transfer_destination")
            left, right = origin.values[23], destination.values[23]
            if (
                origin.ledger_row_id != destination.ledger_row_id
                or origin.source_row != destination.source_row
                or base_rows.get(origin.ledger_row_id)
                != (origin.source_row, origin.mapping_entry_id)
                or origin.mapping_entry_id == destination.mapping_entry_id
                or type(left) is not int
                or type(right) is not int
                or left == 0
                or left + right != 0
            ):
                raise SourceExportError("transfer legs do not balance or lack base lineage")
            # Overlay legs may carry signed deltas, not duplicated raw balances.
            # Both blank is permitted where no amount is available.
            for index in _MONEY:
                left, right = origin.values[index], destination.values[index]
                if left is None and right is None:
                    continue
                if type(left) is not int or type(right) is not int or left + right != 0:
                    raise SourceExportError("transfer monetary columns do not conserve totals")
        for issue in issues:
            if not issue.code.strip() or not issue.reason.strip():
                raise SourceExportError("diagnostic requires a code and reason")
            if issue.amount_rial is not None and type(issue.amount_rial) is not int:
                raise SourceExportError("diagnostic amount must be exact or unknown")
            append_diagnostic(
                (
                    issue.code,
                    issue.reason,
                    issue.source_row,
                    issue.amount_rial,
                    issue.official_reference,
                )
            )
        out = BytesIO()
        book.save(out)
        return out.getvalue()
    finally:
        # Openpyxl only removes its write-only XML files on successful save.
        # Release initialized writers on failure too, including a partial save.
        for sheet in book.worksheets:
            try:
                if not sheet.closed:
                    sheet.close()
            finally:
                writer = sheet._writer
                if writer is not None and writer.out in ALL_TEMP_FILES:
                    writer.cleanup()
        book.close()
