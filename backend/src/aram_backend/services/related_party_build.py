"""Related-party registry build wiring (booklet 3.1 §3 Q6).

Assembles the related-party note (27-2 transactions + 27-3 balances) from a
documented registry of parties and per-party amounts via the pure domain contract
in ``domain/related_party.py``. Every party amount enters only as documented input
with reason + evidence (§8 rules 11/13) and is recorded in the hash-chained audit
log. Net positions and grand totals (with documented Q0-1 residuals) are exposed
for the approval gate. The engine never invents a party or an amount.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.related_party import (
    BalanceTotals,
    PartyBalance,
    PartyTransaction,
    TransactionTotals,
    aggregate_balances,
    aggregate_transactions,
)
from aram_backend.services.audit import append_entry


class RelatedPartyBuildError(ValueError):
    """Raised when a related-party note cannot be assembled safely."""


@dataclass(frozen=True)
class RelatedPartyBuildResult:
    balance_totals: BalanceTotals
    transaction_totals: TransactionTotals


def build_related_party_note(
    session: Session,
    year_id: int,
    *,
    balances: tuple[PartyBalance, ...],
    transactions: tuple[PartyTransaction, ...],
    net_receivable_residual: int = 0,
    net_payable_residual: int = 0,
    actor: str = "",
) -> RelatedPartyBuildResult:
    """Aggregate the registry and audit every documented party amount."""
    bt = aggregate_balances(
        list(balances),
        net_receivable_residual=net_receivable_residual,
        net_payable_residual=net_payable_residual,
    )
    tt = aggregate_transactions(list(transactions))
    for b in balances:
        append_entry(
            session,
            action="related_party_balance_applied",
            actor=actor,
            year_id=year_id,
            payload={
                "party_code": b.party_code,
                "receivable_mr": b.receivable_mr,
                "payable_mr": b.payable_mr,
            },
        )
    for t in transactions:
        append_entry(
            session,
            action="related_party_transaction_applied",
            actor=actor,
            year_id=year_id,
            payload={
                "party_code": t.party_code,
                "transferred_assets_mr": t.transferred_assets_mr,
                "services_mr": t.services_mr,
            },
        )
    session.flush()
    return RelatedPartyBuildResult(balance_totals=bt, transaction_totals=tt)


__all__ = [
    "RelatedPartyBuildError",
    "RelatedPartyBuildResult",
    "build_related_party_note",
]
