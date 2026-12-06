"""Owner-provided disclosure notes (booklet 3.1 §3 Q7; classification O).

Note 1-3 employee headcount and note 28-1 tax-dispute contingencies are printed in
the official workbook but absent from the purely-financial ledger (no headcount or
tax-assessment column). They are classification **O** (official-present): imported
as ``official_workbook_fixture`` for golden/demo only; real-mode year approval
rejects that provenance (ADR-043), so the owner re-supplies them via two-person
ManualInput. The engine validates the printed total identities (headcount total =
Σcategories; tax row total = Σcomponents; grand total = Σrows) but never invents a
value. Pure domain; no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class HeadcountRow:
    label: str
    current: int
    prior: int


@dataclass(frozen=True)
class HeadcountTable:
    rows: tuple[HeadcountRow, ...]
    total_current: int
    total_prior: int
    current_ok: bool
    prior_ok: bool


@dataclass(frozen=True)
class TaxDisputeRow:
    year: str
    components: tuple[int, ...]
    total_mr: int


@dataclass(frozen=True)
class TaxDisputeTable:
    rows: tuple[TaxDisputeRow, ...]
    component_totals: tuple[int, ...]
    grand_total_mr: int
    rows_ok: bool


def parse_headcount_row(data: dict[str, Any]) -> HeadcountRow:
    return HeadcountRow(str(data["label"]), int(data["current"]), int(data["prior"]))


def headcount_table(rows: list[HeadcountRow]) -> HeadcountTable:
    tc = sum(r.current for r in rows)
    tp = sum(r.prior for r in rows)
    return HeadcountTable(tuple(rows), tc, tp, True, True)


def check_headcount(table: HeadcountTable, expected_current: int, expected_prior: int) -> bool:
    return table.total_current == expected_current and table.total_prior == expected_prior


def parse_tax_row(data: dict[str, Any]) -> TaxDisputeRow:
    return TaxDisputeRow(
        str(data["year"]),
        tuple(int(c) for c in data["components"]),
        int(data["total_mr"]),
    )


def tax_dispute_table(rows: list[TaxDisputeRow]) -> TaxDisputeTable:
    n = len(rows[0].components) if rows else 0
    comp = tuple(sum(r.components[i] for r in rows) for i in range(n))
    grand = sum(r.total_mr for r in rows)
    rows_ok = all(sum(r.components) == r.total_mr for r in rows)
    return TaxDisputeTable(tuple(rows), comp, grand, rows_ok)


def check_tax_dispute(
    table: TaxDisputeTable, expected_grand: int, expected_components: tuple[int, ...]
) -> bool:
    return (
        table.rows_ok
        and table.grand_total_mr == expected_grand
        and table.component_totals == expected_components
    )
