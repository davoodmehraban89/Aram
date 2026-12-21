from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from aram_backend.domain.normalization import (
    NormalizationError,
    decimal_from_cell,
    normalize_code,
    normalize_fa,
)
from aram_backend.workbook_inspection import inspect_xlsx


@dataclass(frozen=True)
class LedgerRecord:
    row_number: int
    account_code: str
    general_code: str | None
    account_name: str
    source_year: int
    entry_type: str
    t1_code: str | None
    t2_code: str | None
    t3_code: str | None
    t4_code: str | None
    opening: Decimal
    debit: Decimal
    credit: Decimal
    closing: Decimal
    statement_balance: Decimal | None = None
    source_note: str = ""
    source_detail_note: str = ""
    t5_code: str = ""
    t5_name: str = ""
    source_extensions: tuple[tuple[str, str | None, str | None], ...] = ()
    cap_class: str = ""
    period_turnover: Decimal | None = None
    source_columns: tuple[str | None, ...] = ()
    source_formulas: tuple[
        tuple[str, str | None, str | None, str | None, str | None, str | None], ...
    ] = ()


@dataclass(frozen=True)
class SkippedRow:
    """A source row that could not be imported, with the reason (fail-loud report)."""

    row_number: int
    reason: str


class LedgerParseError(ValueError):
    """Raised when a source ledger row cannot be represented safely."""


_FIELDS = {
    "account_code": "حساب",
    "account_name": "ACCOUNT_NAME",
    "source_year": "year",
    "entry_type": "نوع",
    "t1_code": "T1_CODE",
    "t2_code": "T2_CODE",
    "t3_code": "T3_CODE",
    "t4_code": "T4_CODE",
    "opening": "OPENING",
    "debit": "Debit",
    "credit": "Credit",
    "closing": "CLOSING",
}

_STATEMENT_BALANCE_HEADER = "مانده صورت مالی"
# The source ledger assigns a note per ROW, not per account: one account can
# feed two different notes. Preserving it keeps that split (R3, ADR-032).
_SOURCE_NOTE_HEADER = "یادداشت کل"
# Detail-note (یادداشت جزء): the disclosure display line a row belongs to (Q1).
_SOURCE_DETAIL_NOTE_HEADER = "یادداشت جزء"

_CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp1256")


def parse_general_ledger(
    content: bytes, *, tolerant: bool = False, skipped: list[SkippedRow] | None = None
) -> Iterator[LedgerRecord]:
    """Stream typed XLSX ledger rows without persisting or calculating values.

    Codes are normalized as text (leading zeros preserved, P-03/D-04) and money
    is decoded to exact Decimal via the shortest round-trip repr (D-04). Header
    matching is Persian-normalized (D-05).

    With ``tolerant=True`` (real-ledger import) reclassified rows whose money
    cells are empty are kept with exact zero, ``مانده صورت مالی`` is captured as
    ``statement_balance``, and anomalous rows are skipped into ``skipped``.
    """
    inspection = inspect_xlsx(content, document_type="general_ledger")
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True, keep_links=False)
    try:
        worksheet = workbook[inspection.data_sheet]
        header_values = next(
            worksheet.iter_rows(
                min_row=inspection.header_row,
                max_row=inspection.header_row,
                values_only=True,
            )
        )
        indexes = {
            normalize_fa(str(value)): index
            for index, value in enumerate(header_values)
            if value is not None
        }
        kol_index = indexes.get(normalize_fa("kol"))
        statement_index = indexes.get(normalize_fa(_STATEMENT_BALANCE_HEADER))
        for row_number, values in enumerate(
            worksheet.iter_rows(min_row=inspection.header_row + 1, values_only=True),
            start=inspection.header_row + 1,
        ):
            if not any(value is not None for value in values):
                continue
            if tolerant:
                record, skip = _build_record_tolerant(
                    values, indexes, kol_index, statement_index, row_number
                )
                if skip is not None:
                    if skipped is not None:
                        skipped.append(skip)
                    continue
                if record is not None:
                    yield record
            else:
                yield _build_record(values, indexes, kol_index, row_number)
    finally:
        workbook.close()


def parse_general_ledger_csv(
    content: bytes, *, tolerant: bool = False, skipped: list[SkippedRow] | None = None
) -> Iterator[LedgerRecord]:
    """Stream typed CSV ledger rows (D-06, booklet §8).

    Supports UTF-8, UTF-8-BOM and Windows-1256; sniffs the delimiter; applies the
    same Persian normalization and exact-money rules as the XLSX path. Reading is
    streaming (csv.reader over the decoded text), never materializing all rows.
    With ``tolerant=True`` the same reclassified-row handling as XLSX applies.
    """
    text = _decode_csv(content)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, None)
    if header is None:
        raise LedgerParseError("CSV ledger is empty")
    indexes = {normalize_fa(name): i for i, name in enumerate(header) if name.strip()}
    required = {normalize_fa(name) for name in _FIELDS.values()}
    missing = required.difference(indexes)
    if missing:
        raise LedgerParseError(f"CSV ledger is missing required headers: {sorted(missing)}")
    kol_index = indexes.get(normalize_fa("kol"))
    statement_index = indexes.get(normalize_fa(_STATEMENT_BALANCE_HEADER))
    for row_number, values in enumerate(reader, start=2):
        if not any(value.strip() for value in values):
            continue
        if tolerant:
            record, skip = _build_record_tolerant(
                values, indexes, kol_index, statement_index, row_number
            )
            if skip is not None:
                if skipped is not None:
                    skipped.append(skip)
                continue
            if record is not None:
                yield record
        else:
            yield _build_record(values, indexes, kol_index, row_number)


def parse_ledger(
    content: bytes,
    filename: str,
    *,
    tolerant: bool = False,
    skipped: list[SkippedRow] | None = None,
) -> Iterator[LedgerRecord]:
    """Route to the XLSX or CSV parser by file extension (D-06)."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        return parse_general_ledger_csv(content, tolerant=tolerant, skipped=skipped)
    if lower.endswith(".xlsx"):
        return parse_general_ledger(content, tolerant=tolerant, skipped=skipped)
    raise LedgerParseError("only .xlsx and .csv ledger files are supported")


def _decode_csv(content: bytes) -> str:
    for encoding in _CSV_ENCODINGS:
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise LedgerParseError("CSV encoding must be UTF-8, UTF-8-BOM, or Windows-1256")


def _build_record(values, indexes, kol_index, row_number) -> LedgerRecord:
    def value(field: str):
        i = indexes[normalize_fa(_FIELDS[field])]
        return values[i] if i < len(values) else None

    return LedgerRecord(
        row_number=row_number,
        account_code=_required_code(value("account_code"), row_number, "حساب"),
        general_code=(
            _optional_code(values[kol_index], row_number, "kol")
            if kol_index is not None and kol_index < len(values)
            else None
        ),
        account_name=_required_text(value("account_name"), row_number, "ACCOUNT_NAME"),
        source_year=_required_year(value("source_year"), row_number),
        entry_type=_required_text(value("entry_type"), row_number, "نوع"),
        t1_code=_optional_code(value("t1_code"), row_number, "T1_CODE"),
        t2_code=_optional_code(value("t2_code"), row_number, "T2_CODE"),
        t3_code=_optional_code(value("t3_code"), row_number, "T3_CODE"),
        t4_code=_optional_code(value("t4_code"), row_number, "T4_CODE"),
        opening=_required_decimal(value("opening"), row_number, "OPENING"),
        debit=_required_decimal(value("debit"), row_number, "Debit"),
        credit=_required_decimal(value("credit"), row_number, "Credit"),
        closing=_required_decimal(value("closing"), row_number, "CLOSING"),
        source_detail_note=_detail_note(values, indexes),
    )


def _build_record_tolerant(
    values, indexes, kol_index, statement_index, row_number
) -> tuple[LedgerRecord | None, SkippedRow | None]:
    """Build a record for real-ledger import.

    Reclassified source rows carry only ``مانده صورت مالی`` and leave the
    OPENING/Debit/Credit/CLOSING cells empty; those are stored as exact zero
    (the row is preserved for drill-down, D3). A *non-numeric* money cell is a
    genuine anomaly: the row is skipped and reported (fail-loud, never invented).
    Identity fields (account code/name/year/type) remain strictly required.
    """

    def value(field: str):
        i = indexes[normalize_fa(_FIELDS[field])]
        return values[i] if i < len(values) else None

    def money(field: str, header: str) -> Decimal:
        raw = value(field)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return Decimal(0)
        return _required_decimal(raw, row_number, header)

    try:
        account_code = _required_code(value("account_code"), row_number, "حساب")
        account_name = _required_text(value("account_name"), row_number, "ACCOUNT_NAME")
        source_year = _required_year(value("source_year"), row_number)
        entry_type = _required_text(value("entry_type"), row_number, "نوع")
        opening = money("opening", "OPENING")
        debit = money("debit", "Debit")
        credit = money("credit", "Credit")
        closing = money("closing", "CLOSING")
    except LedgerParseError as exc:
        return None, SkippedRow(row_number=row_number, reason=str(exc))

    statement_balance: Decimal | None = None
    if statement_index is not None and statement_index < len(values):
        raw = values[statement_index]
        if raw is not None and not (isinstance(raw, str) and not raw.strip()):
            try:
                statement_balance = _required_decimal(raw, row_number, _STATEMENT_BALANCE_HEADER)
            except LedgerParseError:
                statement_balance = None

    source_note = ""
    note_index = indexes.get(normalize_fa(_SOURCE_NOTE_HEADER))
    if note_index is not None and note_index < len(values):
        raw_note = values[note_index]
        if raw_note is not None:
            source_note = normalize_fa(str(raw_note)).strip()

    source_detail_note = _detail_note(values, indexes)

    record = LedgerRecord(
        row_number=row_number,
        account_code=account_code,
        general_code=(
            _optional_code(values[kol_index], row_number, "kol")
            if kol_index is not None and kol_index < len(values)
            else None
        ),
        account_name=account_name,
        source_year=source_year,
        entry_type=entry_type,
        t1_code=_optional_code(value("t1_code"), row_number, "T1_CODE"),
        t2_code=_optional_code(value("t2_code"), row_number, "T2_CODE"),
        t3_code=_optional_code(value("t3_code"), row_number, "T3_CODE"),
        t4_code=_optional_code(value("t4_code"), row_number, "T4_CODE"),
        opening=opening,
        debit=debit,
        credit=credit,
        closing=closing,
        statement_balance=statement_balance,
        source_note=source_note,
        source_detail_note=source_detail_note,
    )
    return record, None


def _detail_note(values, indexes) -> str:
    """Read the row's detail-note (یادداشت جزء) label, normalized; "" if absent."""
    i = indexes.get(normalize_fa(_SOURCE_DETAIL_NOTE_HEADER))
    if i is None or i >= len(values):
        return ""
    raw = values[i]
    if raw is None:
        return ""
    return normalize_fa(str(raw)).strip()


def _required_text(value: object, row_number: int, field: str) -> str:
    text = normalize_fa(str(value)) if value is not None else ""
    if not text:
        raise LedgerParseError(f"row {row_number}: {field} is required")
    return text


def _required_year(value: object, row_number: int) -> int:
    parsed = _required_decimal(value, row_number, "year")
    if parsed != parsed.to_integral_value() or parsed <= 0:
        raise LedgerParseError(f"row {row_number}: year must be a positive integer")
    return int(parsed)


def _required_code(value: object, row_number: int, field: str) -> str:
    code = _optional_code(value, row_number, field)
    if code is None:
        raise LedgerParseError(f"row {row_number}: {field} is required")
    return code


def _optional_code(value: object, row_number: int, field: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        return normalize_code(value, row=row_number, field=field)
    except NormalizationError as exc:
        raise LedgerParseError(str(exc)) from exc


def _required_decimal(value: object, row_number: int, field: str) -> Decimal:
    try:
        return decimal_from_cell(value, row=row_number, field=field)
    except NormalizationError as exc:
        raise LedgerParseError(str(exc)) from exc
