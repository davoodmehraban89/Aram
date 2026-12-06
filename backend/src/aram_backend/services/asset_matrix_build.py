"""Multi-column asset roll-forward build wiring (booklet 3.1 §3 Q5).

Assembles the PPE (note 10-الف) and intangible (note 11) asset matrices from
documented per-class cost and accumulated-depreciation roll-forwards via the pure
domain contract in ``domain/asset_matrix.py``. Every movement enters only as a
MovementInput with reason + evidence (§8 rules 11/13) and is recorded in the
hash-chained audit log. Book value = cost closing − depreciation closing; every
column identity (opening + Σmovements = closing) is exposed for the approval gate.
The engine never invents a movement.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.asset_matrix import (
    AssetColumn,
    AssetMatrixResult,
    roll_forward_matrix,
)
from aram_backend.services.audit import append_entry


class AssetMatrixBuildError(ValueError):
    """Raised when an asset matrix cannot be assembled safely."""


@dataclass(frozen=True)
class AssetMatrixBuildResult:
    """The rolled-forward matrix + grand totals + identity verdict."""

    matrix: AssetMatrixResult
    identity_ok: bool


def build_asset_matrix(
    session: Session,
    year_id: int,
    *,
    note: str,
    columns: tuple[AssetColumn, ...],
    actor: str = "",
) -> AssetMatrixBuildResult:
    """Roll every class column forward and audit each documented movement.

    The identity verdict is true only when every cost and depreciation column
    satisfies opening + Σmovements = closing. No movement is fabricated.
    """
    matrix = roll_forward_matrix(list(columns))
    for col in columns:
        for block_name, block in (("cost", col.cost), ("dep", col.dep)):
            for mv in block.movements:
                append_entry(
                    session,
                    action="asset_movement_applied",
                    actor=actor,
                    year_id=year_id,
                    payload={
                        "note": note,
                        "class": col.key,
                        "block": block_name,
                        "label": mv.label,
                        "amount_mr": mv.amount_mr,
                        "reason": mv.reason,
                        "evidence": mv.evidence,
                    },
                )
    session.flush()
    return AssetMatrixBuildResult(matrix=matrix, identity_ok=matrix.all_identity_ok)


__all__ = ["AssetMatrixBuildError", "AssetMatrixBuildResult", "build_asset_matrix"]
