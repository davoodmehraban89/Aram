"""PPE sub-note disclosures (booklet 3.1 §3 Q7; classification O).

Note 10-13 capital items in warehouse, broken down by region: the regional subtotal
plus goods-in-transit equals the warehouse total. Note 10-11 legal ownership of
assets not yet legally transferred: the per-asset amounts sum to the ownership
total. Both are owner-provided breakdowns printed in the official workbook but
absent from the purely-financial ledger (no region/legal-ownership column);
classification O, owner-gated in real mode (ADR-043). The engine validates the
printed total identities but never invents a value. Pure domain; no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WarehouseRegion:
    code: str
    label: str
    current: int
    prior: int


@dataclass(frozen=True)
class WarehouseTable:
    regions: tuple[WarehouseRegion, ...]
    subtotal_current: int
    subtotal_prior: int
    transit_current: int
    transit_prior: int
    total_current: int
    total_prior: int
    subtotal_ok: bool
    total_ok: bool


@dataclass(frozen=True)
class OwnershipRow:
    label: str
    current: float
    prior: float


def parse_region(data: dict[str, Any]) -> WarehouseRegion:
    return WarehouseRegion(
        str(data["code"]), str(data["label"]), int(data["current"]), int(data["prior"])
    )


def warehouse_table(
    regions: list[WarehouseRegion],
    transit_current: int,
    transit_prior: int,
) -> WarehouseTable:
    sc = sum(r.current for r in regions)
    sp = sum(r.prior for r in regions)
    return WarehouseTable(
        regions=tuple(regions),
        subtotal_current=sc,
        subtotal_prior=sp,
        transit_current=transit_current,
        transit_prior=transit_prior,
        total_current=sc + transit_current,
        total_prior=sp + transit_prior,
        subtotal_ok=True,
        total_ok=True,
    )


def check_warehouse(
    table: WarehouseTable,
    expected_subtotal_current: int,
    expected_subtotal_prior: int,
    expected_total_current: int,
    expected_total_prior: int,
) -> bool:
    return (
        table.subtotal_current == expected_subtotal_current
        and table.subtotal_prior == expected_subtotal_prior
        and table.total_current == expected_total_current
        and table.total_prior == expected_total_prior
    )


def parse_ownership_row(data: dict[str, Any]) -> OwnershipRow:
    return OwnershipRow(str(data["label"]), float(data["current"]), float(data["prior"]))


def ownership_total(rows: list[OwnershipRow]) -> tuple[float, float]:
    return sum(r.current for r in rows), sum(r.prior for r in rows)
