"""Single-column account roll-forward (booklet 3.1 §3 Q5; MovementInput).

Many disclosure notes are roll-forwards of one balance: an opening figure, a
sequence of documented movements (provision, payment, addition, depreciation,
disposal, reclassification), and a closing figure. Examples: the tax-payable
roll-forward (note 20-1), dividends payable (note 21), and the per-line
roll-forwards inside the PPE / intangible / provision notes.

Each movement is owner/analyst documented input or a ledger-derived amount; it
enters only as a :class:`MovementInput` with a reason + evidence citation
(§8 rules 11/13). The engine applies movements arithmetically and never invents
one. The roll-forward identity holds by construction:

    closing = opening + sum(movements)

Pure domain: validation + arithmetic, no persistence. Multi-column matrices
(e.g. the PPE cost/depreciation grid) compose several of these roll-forwards.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MovementError(ValueError):
    """Raised when a roll-forward is structurally invalid."""


@dataclass(frozen=True)
class MovementInput:
    """One documented movement: signed million-rial amount with provenance."""

    label: str
    amount_mr: int
    reason: str
    evidence: str


@dataclass(frozen=True)
class BalanceRow:
    """A roll-forward row: label + running balance (million rial)."""

    label: str
    balance_mr: int


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise MovementError(msg)


def parse_movement(raw: dict[str, Any]) -> MovementInput:
    _require(isinstance(raw, dict), "movement must be an object")
    label = str(raw.get("label", "")).strip()
    _require(bool(label), "movement: label required")
    amount = raw.get("amount_mr")
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise MovementError("movement: amount_mr must be an integer")
    reason = str(raw.get("reason", "")).strip()
    evidence = str(raw.get("evidence", "")).strip()
    _require(bool(reason), f"movement {label}: reason required")
    _require(bool(evidence), f"movement {label}: evidence citation required")
    return MovementInput(label, amount, reason, evidence)


def parse_movements(raw: list[dict[str, Any]]) -> tuple[MovementInput, ...]:
    _require(isinstance(raw, list), "movements must be a list")
    return tuple(parse_movement(m) for m in raw)


def roll_forward(opening_mr: int, movements: tuple[MovementInput, ...]) -> list[BalanceRow]:
    """Opening balance row + one running-balance row per movement.

    The first row is the opening balance; each subsequent row applies one movement.
    The final row's balance is the closing figure (opening + sum of movements).
    """
    if not isinstance(opening_mr, int) or isinstance(opening_mr, bool):
        raise MovementError("roll-forward: opening_mr must be an integer")
    balance = opening_mr
    rows = [BalanceRow("opening", balance)]
    for mv in movements:
        balance += mv.amount_mr
        rows.append(BalanceRow(mv.label, balance))
    return rows


def closing_balance(rows: list[BalanceRow]) -> int:
    """The closing balance is the last row's running balance."""
    if not rows:
        raise MovementError("roll-forward: no rows")
    return rows[-1].balance_mr


def check_identity(opening_mr: int, movements: tuple[MovementInput, ...], closing_mr: int) -> bool:
    """opening + sum(movements) == closing (the roll-forward identity)."""
    return opening_mr + sum(m.amount_mr for m in movements) == closing_mr


__all__ = [
    "MovementError",
    "MovementInput",
    "BalanceRow",
    "parse_movement",
    "parse_movements",
    "roll_forward",
    "closing_balance",
    "check_identity",
]
