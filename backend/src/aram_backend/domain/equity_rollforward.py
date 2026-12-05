"""Equity roll-forward (booklet 3.1 §3 Q4; statement of changes in equity).

The official EQ statement is a roll-forward matrix: an opening balance per equity
component, a sequence of documented movements (restatement, net result, capital
reclassification), and a closing balance. Columns (Iranian presentation):

* ``capital``            — سرمایه
* ``capital_reduction``  — کاهش سرمایه در جریان
* ``capital_increase``   — افزایش سرمایه در جریان
* ``legal_reserve``      — اندوخته قانونی
* ``retained``           — زیان انباشته (accumulated loss, signed)
* ``total``              — جمع کل (derived: sum of the five components)

Every movement is owner/analyst documented input or the IS net result; the engine
applies them arithmetically and never invents a movement (§8 rules 11/13). The
roll-forward identity (C-09) holds by construction: each row's closing balance =
its opening balance + the row's movement, and the running balance carries forward.
C-08 (IS net result == change in retained earnings) is checkable from the rows.

Pure domain: validation + arithmetic, no persistence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

COMPONENTS = ("capital", "capital_reduction", "capital_increase", "legal_reserve", "retained")


class EquityRollforwardError(ValueError):
    """Raised when an equity roll-forward is structurally invalid."""


@dataclass(frozen=True)
class EquityMovement:
    """One documented equity movement: per-component signed million-rial deltas."""

    label: str
    deltas: dict[str, int]
    reason: str
    evidence: str

    def total(self) -> int:
        return sum(self.deltas.get(c, 0) for c in COMPONENTS)


@dataclass(frozen=True)
class EquityRow:
    """A roll-forward row: label, per-component balance, derived total."""

    label: str
    balances: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.balances.get(c, 0) for c in COMPONENTS)


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise EquityRollforwardError(msg)


def _parse_movement(raw: dict[str, Any]) -> EquityMovement:
    _require(isinstance(raw, dict), "equity movement must be an object")
    label = str(raw.get("label", "")).strip()
    _require(bool(label), "equity movement: label required")
    deltas_raw = raw.get("deltas", {})
    _require(isinstance(deltas_raw, dict), "equity movement: deltas must be an object")
    deltas: dict[str, int] = {}
    for comp, amount in deltas_raw.items():
        _require(comp in COMPONENTS, f"equity movement: unknown component {comp!r}")
        if not isinstance(amount, int) or isinstance(amount, bool):
            raise EquityRollforwardError("equity movement: delta must be an integer")
        deltas[comp] = amount
    reason = str(raw.get("reason", "")).strip()
    evidence = str(raw.get("evidence", "")).strip()
    _require(bool(reason), f"equity movement {label}: reason required")
    _require(bool(evidence), f"equity movement {label}: evidence citation required")
    return EquityMovement(label, deltas, reason, evidence)


def parse_movements(raw: list[dict[str, Any]]) -> tuple[EquityMovement, ...]:
    _require(isinstance(raw, list), "equity movements must be a list")
    return tuple(_parse_movement(m) for m in raw)


def roll_forward(opening: dict[str, int], movements: tuple[EquityMovement, ...]) -> list[EquityRow]:
    """Opening balance row + one balance row per movement (running balances).

    The first row is the opening balance; each subsequent row applies one movement
    to the running balance. Totals are derived (never stored), so the roll-forward
    identity C-09 holds by construction.
    """
    for comp in opening:
        _require(comp in COMPONENTS, f"equity opening: unknown component {comp!r}")
    balance = {c: int(opening.get(c, 0)) for c in COMPONENTS}
    rows = [EquityRow("opening", dict(balance))]
    for mv in movements:
        for comp, amount in mv.deltas.items():
            balance[comp] += amount
        rows.append(EquityRow(mv.label, dict(balance)))
    return rows


def check_identity(rows: list[EquityRow]) -> bool:
    """C-09: every row's total equals the sum of its components (derived total)."""
    return all(row.total == sum(row.balances.get(c, 0) for c in COMPONENTS) for row in rows)


def retained_change(rows: list[EquityRow], start_label: str, end_label: str) -> int:
    """C-08 helper: change in retained earnings between two labelled rows."""
    by_label = {r.label: r for r in rows}
    if start_label not in by_label or end_label not in by_label:
        raise EquityRollforwardError(f"equity rows missing: {start_label!r} / {end_label!r}")
    return by_label[end_label].balances.get("retained", 0) - by_label[start_label].balances.get(
        "retained", 0
    )


__all__ = [
    "COMPONENTS",
    "EquityRollforwardError",
    "EquityMovement",
    "EquityRow",
    "parse_movements",
    "roll_forward",
    "check_identity",
    "retained_change",
]
