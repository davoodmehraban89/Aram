"""Account-level aggregation over raw ledger rows (compute layer, D3/P-01).

Raw LedgerBalance rows are stored one-per-source-row (never collapsed on import).
Account totals are derived here, in the compute layer, by exact Decimal summation
of the latest import version. This keeps drill-down intact while giving the
statement/preflight/mapping services the account-level figures they need.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.models import LedgerBalance

_ZERO = Decimal(0)


@dataclass(frozen=True)
class AccountTotal:
    account_full_code: str
    account_name: str
    opening: Decimal
    debit: Decimal
    credit: Decimal
    closing: Decimal
    row_count: int
    first_source_row: int


def latest_import_version(session: Session, year_id: int) -> int | None:
    return session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )


def latest_raw_rows(session: Session, year_id: int) -> list[LedgerBalance]:
    version = latest_import_version(session, year_id)
    if version is None:
        return []
    return list(
        session.scalars(
            select(LedgerBalance)
            .where(LedgerBalance.year_id == year_id, LedgerBalance.import_version == version)
            .order_by(LedgerBalance.source_row)
        ).all()
    )


def aggregate_by_account(session: Session, year_id: int) -> dict[str, AccountTotal]:
    """Sum raw rows per canonical account (exact Decimal, no rounding)."""
    totals: dict[str, AccountTotal] = {}
    for row in latest_raw_rows(session, year_id):
        existing = totals.get(row.account_full_code)
        if existing is None:
            totals[row.account_full_code] = AccountTotal(
                account_full_code=row.account_full_code,
                account_name=row.account_name,
                opening=row.opening,
                debit=row.debit,
                credit=row.credit,
                closing=row.closing,
                row_count=1,
                first_source_row=row.source_row,
            )
        else:
            totals[row.account_full_code] = AccountTotal(
                account_full_code=existing.account_full_code,
                account_name=existing.account_name,
                opening=existing.opening + row.opening,
                debit=existing.debit + row.debit,
                credit=existing.credit + row.credit,
                closing=existing.closing + row.closing,
                row_count=existing.row_count + 1,
                first_source_row=min(existing.first_source_row, row.source_row),
            )
    return totals


__all__ = ["AccountTotal", "aggregate_by_account", "latest_import_version", "latest_raw_rows"]
