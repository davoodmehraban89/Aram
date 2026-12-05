"""Single-column roll-forward build wiring (booklet 3.1 §3 Q5; MovementInput).

Assembles a note roll-forward (tax payable, dividends payable, per-line PPE /
intangible / provision roll-forwards) from a documented opening balance and a
sequence of documented movements, via the pure-domain contract in
``domain/movement.py``. Each movement is owner/analyst documented input or a
ledger-derived amount; it enters only as a MovementInput with reason + evidence
(§8 rules 11/13). Every applied movement is recorded in the hash-chained audit log.
The roll-forward identity (opening + sum(movements) = closing) is exposed for the
approval gate. The engine never invents a movement.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.movement import BalanceRow, MovementInput, closing_balance, roll_forward
from aram_backend.services.audit import append_entry


class MovementBuildError(ValueError):
    """Raised when a roll-forward cannot be assembled safely."""


@dataclass(frozen=True)
class MovementBuildResult:
    """The rolled-forward balance rows + closing figure + identity verdict."""

    rows: tuple[BalanceRow, ...]
    closing_mr: int
    identity_ok: bool


def build_rollforward(
    session: Session,
    year_id: int,
    *,
    note: str,
    opening_mr: int,
    movements: tuple[MovementInput, ...],
    expected_closing: int | None = None,
    actor: str = "",
) -> MovementBuildResult:
    """Roll a single balance forward and audit every documented movement.

    ``expected_closing`` (the official closing balance) enables the identity check;
    when omitted the closing is derived and the check is trivially true. No movement
    is fabricated; an empty movement list yields the opening row only.
    """
    rows = roll_forward(opening_mr, movements)
    closing = closing_balance(rows)
    for mv in movements:
        append_entry(
            session,
            action="movement_applied",
            actor=actor,
            year_id=year_id,
            payload={
                "note": note,
                "label": mv.label,
                "amount_mr": mv.amount_mr,
                "reason": mv.reason,
                "evidence": mv.evidence,
            },
        )
    session.flush()
    identity_ok = expected_closing is None or closing == expected_closing
    return MovementBuildResult(rows=tuple(rows), closing_mr=closing, identity_ok=identity_ok)


__all__ = ["MovementBuildError", "MovementBuildResult", "build_rollforward"]
