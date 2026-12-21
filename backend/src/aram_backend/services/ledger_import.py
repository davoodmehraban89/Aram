"""Persist parsed ledger rows as RAW LedgerBalance records (D-01, D3, P-01).

One LedgerBalance row per source ledger row, preserving ``source_row`` so every
figure is traceable to its exact origin (file/sheet/row). **No aggregation happens
here** — aggregation is a compute-layer concern (see ``ledger_aggregate`` and the
statement/preflight services). This preserves drill-down (D3) and the sacred-source
principle (P-01): raw rows are never collapsed or rewritten on the way in.

The canonical account identity is ``general + subsidiary`` (ADR-014). The caller
owns the transaction.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.models import LedgerBalance


def import_ledger_balances(
    session: Session,
    *,
    year_id: int,
    source_document_id: int,
    records: Iterable[LedgerRecord],
    source_sheet: str = "Source",
    import_version: int = 1,
) -> int:
    """Persist each parsed record as a distinct raw row; return the row count.

    Raises on a uniqueness conflict (re-importing the same source rows under the
    same import version). A new import for a Draft year uses a new
    ``import_version``; prior versions remain immutable snapshots.
    """
    count = 0
    for record in records:
        levels = ledger_to_pilot(
            kol=record.general_code,
            hesab=record.account_code,
            t1=record.t1_code,
            t2=record.t2_code,
            t3=record.t3_code,
            t4=record.t4_code,
            row=record.row_number,
        )
        session.add(
            LedgerBalance(
                year_id=year_id,
                source_document_id=source_document_id,
                source_sheet=source_sheet,
                source_row=record.row_number,
                import_version=import_version,
                account_full_code=canonical_full_code(levels),
                general_code=levels.general_code,
                subsidiary_code=levels.subsidiary_code,
                detail1_code=levels.detail1_code,
                detail2_code=levels.detail2_code,
                detail3_code=levels.detail3_code,
                detail4_code=levels.detail4_code,
                detail5_code=record.t5_code,
                detail5_name=record.t5_name,
                account_name=record.account_name,
                opening=record.opening,
                debit=record.debit,
                credit=record.credit,
                closing=record.closing,
                statement_balance=record.statement_balance,
                source_note=record.source_note,
                source_detail_note=record.source_detail_note,
                source_extensions_json=[
                    {"column": column, "value": value, "formula": formula}
                    for column, value, formula in record.source_extensions
                ],
                entry_type=record.entry_type,
            )
        )
        count += 1
    session.flush()
    return count


__all__ = ["import_ledger_balances"]
