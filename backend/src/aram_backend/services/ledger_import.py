"""Persist parsed ledger rows as exact LedgerBalance records (D-01).

One balance row per ``(year_id, account_full_code, import_version)``. Rows that
share an account are aggregated by exact Decimal summation (no float, no
rounding). The canonical account identity is ``general + subsidiary`` (ADR-014).
The caller owns the transaction. Full-ledger semantics (entry-type filtering,
None-money handling, lineage edges) are delivered in Phase 1; this service is the
Phase-0 persistence foundation proven by a small-sample exact round-trip.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy.orm import Session

from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.models import LedgerBalance

_ZERO = Decimal(0)


def import_ledger_balances(
    session: Session,
    *,
    year_id: int,
    source_document_id: int,
    records: Iterable[LedgerRecord],
    source_sheet: str = "Source",
    import_version: int = 1,
) -> int:
    """Aggregate parsed records by account and persist exact balances.

    Returns the number of distinct account balances written. Raises on a
    uniqueness conflict (re-using an import version); a new import for a Draft
    year must use a new ``import_version``.
    """
    aggregated: dict[str, dict[str, object]] = {}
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
        full_code = canonical_full_code(levels)
        bucket = aggregated.get(full_code)
        if bucket is None:
            aggregated[full_code] = {
                "levels": levels,
                "account_name": record.account_name,
                "entry_type": record.entry_type,
                "source_row": record.row_number,
                "opening": record.opening,
                "debit": record.debit,
                "credit": record.credit,
                "closing": record.closing,
            }
        else:
            for key in ("opening", "debit", "credit", "closing"):
                bucket[key] = bucket[key] + getattr(record, key)  # type: ignore[operator]
            bucket["source_row"] = min(bucket["source_row"], record.row_number)  # type: ignore[type-var]

    for full_code, bucket in aggregated.items():
        levels = bucket["levels"]
        session.add(
            LedgerBalance(
                year_id=year_id,
                source_document_id=source_document_id,
                source_sheet=source_sheet,
                source_row=bucket["source_row"],
                import_version=import_version,
                account_full_code=full_code,
                general_code=levels.general_code,
                subsidiary_code=levels.subsidiary_code,
                detail1_code=levels.detail1_code,
                detail2_code=levels.detail2_code,
                detail3_code=levels.detail3_code,
                detail4_code=levels.detail4_code,
                account_name=bucket["account_name"],
                opening=bucket["opening"],
                debit=bucket["debit"],
                credit=bucket["credit"],
                closing=bucket["closing"],
                entry_type=bucket["entry_type"],
            )
        )
    session.flush()
    return len(aggregated)


__all__ = ["import_ledger_balances"]
