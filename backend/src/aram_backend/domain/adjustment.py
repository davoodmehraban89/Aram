"""Statement adjustment layer (booklet 3 B1-03, K-3; ADR-038/039).

A statement adjustment is a *documented*, audited change to a note's presentation
total — never an estimate. Three kinds:

* ``reclass``  — a statement-level reclassification between notes (e.g. the
  official IS column-11 reclass between other income / other expenses, K-3).
* ``derived``  — a derived note value computed from documented components (e.g.
  the income-tax charge = closing provision − opening provision + tax paid, where
  the provision balances are ledger-derived and the paid figure is a documented
  manual input cited from the official tax note).
* ``rewrite``  — a type-``o`` source-row reclassification (a mislabeled ledger row
  presented under its correct note, K-1).

Every adjustment carries a reason and an evidence citation; the build records it
in the hash-chained audit log. Amounts are signed **million rial** integers (the
display unit, K-2); the engine never guesses an amount. Company-specific amounts
live in packs/DB data, not source code (booklet 2 ب‌1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

ADJUSTMENT_KINDS = frozenset({"reclass", "derived", "rewrite"})
STATEMENT_TYPES = frozenset({"BS", "IS", "CF", "EQ"})


class AdjustmentError(ValueError):
    """Raised when an adjustment is structurally invalid (never coerced)."""


@dataclass(frozen=True)
class Adjustment:
    """One documented, audited change to a note's presentation total."""

    note_number: str
    statement: str
    amount_mr: int
    kind: str
    reason: str
    evidence: str


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise AdjustmentError(msg)


def parse_adjustment(raw: dict[str, Any]) -> Adjustment:
    """Validate one adjustment dict (raises AdjustmentError)."""
    _require(isinstance(raw, dict), "adjustment must be an object")
    note_number = str(raw.get("note", "")).strip()
    _require(bool(note_number), "adjustment: note number required")
    statement = str(raw.get("statement", "")).strip()
    _require(statement in STATEMENT_TYPES, f"adjustment: bad statement {statement!r}")
    kind = str(raw.get("kind", "")).strip()
    _require(
        kind in ADJUSTMENT_KINDS, f"adjustment: kind {kind!r} not in {sorted(ADJUSTMENT_KINDS)}"
    )
    amount = raw.get("amount_mr")
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise AdjustmentError("adjustment: amount_mr must be an integer")
    reason = str(raw.get("reason", "")).strip()
    evidence = str(raw.get("evidence", "")).strip()
    _require(bool(reason), f"adjustment {note_number}: reason required (no silent adjustments)")
    _require(bool(evidence), f"adjustment {note_number}: evidence citation required")
    return Adjustment(
        note_number=note_number,
        statement=statement,
        amount_mr=amount,
        kind=kind,
        reason=reason,
        evidence=evidence,
    )


def parse_adjustments(raw: list[Any]) -> tuple[Adjustment, ...]:
    """Validate a list of adjustment dicts into a tuple."""
    _require(isinstance(raw, list), "adjustments must be a list")
    return tuple(parse_adjustment(r) for r in raw)


__all__ = [
    "Adjustment",
    "AdjustmentError",
    "parse_adjustment",
    "parse_adjustments",
    "ADJUSTMENT_KINDS",
    "STATEMENT_TYPES",
]
