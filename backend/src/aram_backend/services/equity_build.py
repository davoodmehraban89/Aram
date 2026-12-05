"""Equity roll-forward build wiring (booklet 3.1 §3 Q4).

Assembles the statement of changes in equity from a documented opening balance and
a sequence of documented movements (restatement, IS net result, capital
reclassification), via the pure-domain contract in ``domain/equity_rollforward.py``.
Every movement is owner/analyst documented input or the IS net result; the engine
applies them arithmetically and never invents a movement (§8 rules 11/13). Each
applied movement is recorded in the hash-chained audit log. The roll-forward
identity (C-09) holds by construction; C-08 (IS net result == retained change) is
exposed for the approval gate.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.equity_rollforward import (
    EquityMovement,
    EquityRow,
    check_identity,
    roll_forward,
)
from aram_backend.services.audit import append_entry


class EquityBuildError(ValueError):
    """Raised when an equity roll-forward cannot be assembled safely."""


@dataclass(frozen=True)
class EquityBuildResult:
    """The rolled-forward equity rows + the C-09 identity verdict."""

    rows: tuple[EquityRow, ...]
    identity_ok: bool


def build_equity_rollforward(
    session: Session,
    year_id: int,
    *,
    opening: dict[str, int],
    movements: tuple[EquityMovement, ...],
    actor: str = "",
) -> EquityBuildResult:
    """Roll the equity forward and audit every documented movement.

    ``opening`` maps equity component -> opening million-rial balance;
    ``movements`` are the documented per-component deltas in presentation order.
    Returns the balance rows (opening + one per movement) and the C-09 verdict.
    No movement is fabricated; an empty movement list yields the opening row only.
    """
    rows = roll_forward(opening, movements)
    for mv in movements:
        append_entry(
            session,
            action="equity_movement_applied",
            actor=actor,
            year_id=year_id,
            payload={
                "label": mv.label,
                "deltas": mv.deltas,
                "total": mv.total(),
                "reason": mv.reason,
                "evidence": mv.evidence,
            },
        )
    session.flush()
    return EquityBuildResult(rows=tuple(rows), identity_ok=check_identity(rows))


__all__ = ["EquityBuildError", "EquityBuildResult", "build_equity_rollforward"]
