"""Persist parsed ledger rows as RAW LedgerBalance records (D-01, D3, P-01).

One LedgerBalance row per source ledger row, preserving source coordinates. No
aggregation happens here; the caller owns the transaction and import version.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot
from aram_backend.domain.mapping_resolution import MappingResolutionStatus, MappingResolver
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
    ledger_source_version_id: int | None = None,
    mapping_resolver: MappingResolver | None = None,
) -> int:
    """Persist each parsed record as a distinct raw row; return the row count.

    Raises on a uniqueness conflict. A new Draft import uses a new version; prior
    versions remain immutable snapshots. Mapping is optional for legacy callers.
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
        resolution = (
            mapping_resolver.resolve(
                account_code=record.account_code,
                entry_type=record.entry_type,
                t1_code=record.t1_code,
                t4_code=record.t4_code,
                cap_class=record.cap_class,
            )
            if mapping_resolver is not None
            else None
        )
        session.add(
            LedgerBalance(
                year_id=year_id,
                source_document_id=source_document_id,
                source_sheet=source_sheet,
                source_row=record.row_number,
                import_version=import_version,
                ledger_source_version_id=ledger_source_version_id,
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
                period_turnover=record.period_turnover,
                source_note=record.source_note,
                source_detail_note=record.source_detail_note,
                source_columns_json=list(record.source_columns),
                source_formulas_json=[
                    {
                        "column": column,
                        "formula": formula,
                        "cached_value": cached_value,
                        "formula_type": formula_type,
                        "shared_index": shared_index,
                        "reference": reference,
                    }
                    for (
                        column,
                        formula,
                        cached_value,
                        formula_type,
                        shared_index,
                        reference,
                    ) in record.source_formulas
                ],
                source_extensions_json=[
                    {"column": column, "value": value, "formula": formula}
                    for column, value, formula in record.source_extensions
                ],
                mapping_source_entry_id=(
                    resolution.entry.id
                    if resolution is not None
                    and resolution.status is MappingResolutionStatus.MATCHED
                    and resolution.entry is not None
                    else None
                ),
                mapping_status=(
                    resolution.status.value if resolution is not None else "not_resolved"
                ),
                mapping_candidate_entry_ids_json=(
                    list(resolution.candidate_ids) if resolution is not None else []
                ),
                entry_type=record.entry_type,
            )
        )
        count += 1
        if count % 1000 == 0:
            session.flush()
    session.flush()
    return count


__all__ = ["import_ledger_balances"]
