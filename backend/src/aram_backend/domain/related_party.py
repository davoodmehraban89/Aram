"""Related-party registry (booklet 3.1 §3 Q6; notes 27-2 / 27-3).

A registry of related parties carries per-party transactions (note 27-2:
transferred assets + services) and balances (note 27-3: trade receivable +
payable). The net position per party is receivable + payable (payable ≤ 0), split
into a net receivable (max(net, 0)) and a net payable (min(net, 0)). Grand totals
aggregate the per-party figures; the net grand totals may carry a documented
Q0-1 rounding residual (±1) so they equal the official printed totals. Pure
domain; no I/O; the engine never invents a party or an amount.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RelatedParty:
    code: str
    name: str
    category: str


@dataclass(frozen=True)
class PartyBalance:
    party_code: str
    receivable_mr: int
    payable_mr: int


@dataclass(frozen=True)
class PartyNet:
    party_code: str
    net_mr: int
    net_receivable_mr: int
    net_payable_mr: int


@dataclass(frozen=True)
class PartyTransaction:
    party_code: str
    transferred_assets_mr: int
    services_mr: int


@dataclass(frozen=True)
class BalanceTotals:
    total_receivable_mr: int
    total_payable_mr: int
    total_net_receivable_mr: int
    total_net_payable_mr: int


@dataclass(frozen=True)
class TransactionTotals:
    total_transferred_assets_mr: int
    total_services_mr: int


def net_balance(receivable_mr: int, payable_mr: int) -> PartyNet:
    """Split a party's gross receivable/payable into net receivable / payable."""
    net = receivable_mr + payable_mr
    return PartyNet(
        party_code="",
        net_mr=net,
        net_receivable_mr=max(net, 0),
        net_payable_mr=min(net, 0),
    )


def party_net(balance: PartyBalance) -> PartyNet:
    n = net_balance(balance.receivable_mr, balance.payable_mr)
    return PartyNet(balance.party_code, n.net_mr, n.net_receivable_mr, n.net_payable_mr)


def parse_balance(data: dict[str, Any]) -> PartyBalance:
    return PartyBalance(
        party_code=str(data.get("code", "")),
        receivable_mr=int(data["receivable_mr"]),
        payable_mr=int(data["payable_mr"]),
    )


def parse_transaction(data: dict[str, Any]) -> PartyTransaction:
    return PartyTransaction(
        party_code=str(data.get("code", "")),
        transferred_assets_mr=int(data["transferred_assets_mr"]),
        services_mr=int(data["services_mr"]),
    )


def aggregate_balances(
    balances: list[PartyBalance],
    *,
    net_receivable_residual: int = 0,
    net_payable_residual: int = 0,
) -> BalanceTotals:
    """Sum gross + net positions; documented residuals reconcile the net totals.

    Per-party nets are exact. The grand-total net receivable/payable may differ
    from the raw sum by a documented Q0-1 rounding residual (±1), supplied here so
    the totals equal the official printed figures.
    """
    nets = [party_net(b) for b in balances]
    return BalanceTotals(
        total_receivable_mr=sum(b.receivable_mr for b in balances),
        total_payable_mr=sum(b.payable_mr for b in balances),
        total_net_receivable_mr=sum(n.net_receivable_mr for n in nets) + net_receivable_residual,
        total_net_payable_mr=sum(n.net_payable_mr for n in nets) + net_payable_residual,
    )


def aggregate_transactions(transactions: list[PartyTransaction]) -> TransactionTotals:
    return TransactionTotals(
        total_transferred_assets_mr=sum(t.transferred_assets_mr for t in transactions),
        total_services_mr=sum(t.services_mr for t in transactions),
    )
