"""Multi-column asset roll-forwards (PPE note 10-الف / intangible note 11).

Each asset class column carries a cost block and an accumulated-depreciation
block; each block is a single-column roll-forward (opening + movements = closing)
reusing :mod:`aram_backend.domain.movement`. Book value = cost closing −
accumulated-depreciation closing. The matrix aggregates per-class columns and a
grand total, and verifies every column identity. Pure domain; no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aram_backend.domain.movement import (
    BalanceRow,
    MovementInput,
    closing_balance,
    parse_movements,
    roll_forward,
)


@dataclass(frozen=True)
class AssetBlock:
    """One cost or accumulated-depreciation roll-forward for a class column."""

    opening_mr: int
    movements: tuple[MovementInput, ...]
    closing_mr: int


@dataclass(frozen=True)
class AssetColumn:
    """A single asset class: cost + accumulated-depreciation blocks."""

    key: str
    label: str
    cost: AssetBlock
    dep: AssetBlock


@dataclass(frozen=True)
class AssetColumnResult:
    key: str
    label: str
    cost_rows: tuple[BalanceRow, ...]
    dep_rows: tuple[BalanceRow, ...]
    cost_closing_mr: int
    dep_closing_mr: int
    book_value_mr: int
    cost_identity_ok: bool
    dep_identity_ok: bool


@dataclass(frozen=True)
class AssetMatrixResult:
    columns: tuple[AssetColumnResult, ...]
    total_cost_mr: int
    total_dep_mr: int
    total_book_value_mr: int
    all_identity_ok: bool


def parse_block(data: dict[str, Any]) -> AssetBlock:
    return AssetBlock(
        opening_mr=int(data["opening"]),
        movements=tuple(parse_movements(data["movements"])),
        closing_mr=int(data["closing"]),
    )


def parse_column(data: dict[str, Any]) -> AssetColumn:
    return AssetColumn(
        key=str(data["key"]),
        label=str(data["label"]),
        cost=parse_block(data["cost"]),
        dep=parse_block(data["dep"]),
    )


def roll_forward_column(column: AssetColumn) -> AssetColumnResult:
    cost_rows = roll_forward(column.cost.opening_mr, column.cost.movements)
    dep_rows = roll_forward(column.dep.opening_mr, column.dep.movements)
    cost_close = closing_balance(cost_rows)
    dep_close = closing_balance(dep_rows)
    return AssetColumnResult(
        key=column.key,
        label=column.label,
        cost_rows=tuple(cost_rows),
        dep_rows=tuple(dep_rows),
        cost_closing_mr=cost_close,
        dep_closing_mr=dep_close,
        book_value_mr=cost_close - dep_close,
        cost_identity_ok=cost_close == column.cost.closing_mr,
        dep_identity_ok=dep_close == column.dep.closing_mr,
    )


def roll_forward_matrix(columns: list[AssetColumn]) -> AssetMatrixResult:
    results = [roll_forward_column(c) for c in columns]
    total_cost = sum(r.cost_closing_mr for r in results)
    total_dep = sum(r.dep_closing_mr for r in results)
    return AssetMatrixResult(
        columns=tuple(results),
        total_cost_mr=total_cost,
        total_dep_mr=total_dep,
        total_book_value_mr=total_cost - total_dep,
        all_identity_ok=all(r.cost_identity_ok and r.dep_identity_ok for r in results),
    )
