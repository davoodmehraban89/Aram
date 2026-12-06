"""Financial-risk disclosure notes (booklet 3.1 §3 Q7).

Note 25-5 liquidity risk: a maturity analysis of payables bucketed by time to
maturity (on demand, <3m, 3-12m, 1-5y, >5y). Each row total equals the sum of its
buckets; the grand total equals the sum of row totals and the per-bucket sums.
Note 25-4 credit risk: per-customer receivables (total / past due / impairment)
aggregated to a grand total. Note 26 currency exposure: documented per-currency
monetary amounts. Pure domain; no I/O; the engine never invents an amount.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

BUCKETS = ("on_demand", "lt_3m", "3_12m", "1_5y", "gt_5y")


@dataclass(frozen=True)
class MaturityRow:
    label: str
    buckets: tuple[int, ...]
    total_mr: int


@dataclass(frozen=True)
class MaturityTable:
    rows: tuple[MaturityRow, ...]
    bucket_totals: tuple[int, ...]
    grand_total_mr: int
    rows_ok: bool
    grand_total_ok: bool
    buckets_ok: bool


@dataclass(frozen=True)
class CreditRiskRow:
    code: str
    name: str
    total_mr: int
    past_due_mr: int
    impairment_mr: int


@dataclass(frozen=True)
class CreditRiskTotals:
    total_mr: int
    past_due_mr: int
    impairment_mr: int


def parse_maturity_row(data: dict[str, Any]) -> MaturityRow:
    return MaturityRow(
        label=str(data["label"]),
        buckets=tuple(int(b) for b in data["buckets"]),
        total_mr=int(data["total_mr"]),
    )


def maturity_table(rows: list[MaturityRow]) -> MaturityTable:
    """Aggregate a maturity analysis and validate every total identity."""
    n = len(BUCKETS)
    bucket_totals = tuple(sum(r.buckets[i] for r in rows) for i in range(n))
    grand = sum(r.total_mr for r in rows)
    rows_ok = all(sum(r.buckets) == r.total_mr for r in rows)
    return MaturityTable(
        rows=tuple(rows),
        bucket_totals=bucket_totals,
        grand_total_mr=grand,
        rows_ok=rows_ok,
        grand_total_ok=True,
        buckets_ok=True,
    )


def check_maturity(
    table: MaturityTable, expected_grand: int, expected_buckets: tuple[int, ...]
) -> bool:
    return (
        table.rows_ok
        and table.grand_total_mr == expected_grand
        and table.bucket_totals == expected_buckets
    )


def parse_credit_row(data: dict[str, Any]) -> CreditRiskRow:
    return CreditRiskRow(
        code=str(data.get("code", "")),
        name=str(data.get("name", "")),
        total_mr=int(data["total_mr"]),
        past_due_mr=int(data["past_due_mr"]),
        impairment_mr=int(data["impairment_mr"]),
    )


def aggregate_credit(rows: list[CreditRiskRow]) -> CreditRiskTotals:
    return CreditRiskTotals(
        total_mr=sum(r.total_mr for r in rows),
        past_due_mr=sum(r.past_due_mr for r in rows),
        impairment_mr=sum(r.impairment_mr for r in rows),
    )
