"""Safe intake and conversion for the original 1404 Source workbook."""

from __future__ import annotations

from decimal import Decimal

from aram_backend.ledger_parser import LedgerRecord
from aram_backend.source_1404_rows import SourceRow


class LedgerSourceError(ValueError):
    """The source ledger cannot be safely previewed or imported."""


def source_row_to_ledger_record(row: SourceRow) -> LedgerRecord:
    """Convert one validated 1404 physical Source row without dropping columns."""
    if row.year != 1404:
        raise LedgerSourceError(
            f"Source row {row.source_row}: comparative or invalid year is not importable"
        )
    if row.issues:
        details = ", ".join(f"{issue.column}: {issue.reason}" for issue in row.issues)
        raise LedgerSourceError(f"Source row {row.source_row}: {details}")

    values = row.values

    def money(name: str, *, blank_zero: bool) -> Decimal | None:
        value = row.amounts[name]
        if value is None:
            return Decimal(0) if blank_zero else None
        return Decimal(value)

    return LedgerRecord(
        row_number=row.source_row,
        account_code=values[4] or "",
        general_code=values[7],
        account_name=values[10] or "",
        source_year=row.year,
        entry_type=values[5] or "",
        t1_code=values[11],
        t2_code=values[13],
        t3_code=values[15],
        t4_code=values[17],
        opening=money("OPENING", blank_zero=True) or Decimal(0),
        debit=money("Debit", blank_zero=True) or Decimal(0),
        credit=money("Credit", blank_zero=True) or Decimal(0),
        closing=money("CLOSING", blank_zero=True) or Decimal(0),
        statement_balance=money("مانده صورت مالی", blank_zero=False),
        source_note=values[0] or "",
        source_detail_note=values[2] or "",
        cap_class=values[3] or "",
        period_turnover=money("PERIODTURNOVER", blank_zero=False),
        source_columns=values,
        source_extensions=tuple(
            (cell.column, cell.value, cell.formula) for cell in row.extra_cells
        ),
    )
