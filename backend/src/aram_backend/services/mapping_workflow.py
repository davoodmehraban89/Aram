"""Unknown-account queue and mapping carry-forward (Phase 2, D1/D4).

The queue lists active accounts that have no mapping (C-04); resolving them is
mandatory before approval. Carry-forward copies a prior year's notes + mappings
into a new Draft year so 1403 -> 1404 continuity does not start from scratch.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    MappingRule,
    NoteDefinition,
)
from aram_backend.services.ledger_aggregate import aggregate_by_account

_ZERO = Decimal(0)


class CarryForwardError(ValueError):
    """Raised when carry-forward is attempted on an invalid state."""


def unknown_accounts(session: Session, year_id: int) -> list[dict[str, object]]:
    """Active accounts with no mapping, aggregated from raw rows (compute layer)."""
    mapped = {
        r.account_code
        for r in session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all()
    }
    queue = []
    for code, total in aggregate_by_account(session, year_id).items():
        if code in mapped:
            continue
        if any(getattr(total, k) != _ZERO for k in ("opening", "debit", "credit", "closing")):
            queue.append(
                {
                    "account_full_code": code,
                    "account_name": total.account_name,
                    "closing": str(total.closing),
                    "source_row": total.first_source_row,
                    "row_count": total.row_count,
                }
            )
    queue.sort(key=lambda item: str(item["account_full_code"]))
    return queue


@dataclass(frozen=True)
class CarryForwardResult:
    notes_created: int
    mappings_created: int


def carry_forward_mappings(
    session: Session, from_year_id: int, to_year_id: int
) -> CarryForwardResult:
    target = session.get(FiscalYear, to_year_id)
    if target is None:
        raise CarryForwardError(f"target year {to_year_id} does not exist")
    if target.status != FiscalYearStatus.DRAFT:
        raise CarryForwardError("carry-forward target must be a Draft year")

    source_notes = session.scalars(
        select(NoteDefinition).where(NoteDefinition.year_id == from_year_id)
    ).all()
    note_map: dict[int, int] = {}
    notes_created = 0
    for note in source_notes:
        existing = session.scalar(
            select(NoteDefinition)
            .where(
                NoteDefinition.year_id == to_year_id, NoteDefinition.note_number == note.note_number
            )
            .order_by(NoteDefinition.version.desc())
            .limit(1)
        )
        if existing is None:
            existing = NoteDefinition(
                year_id=to_year_id,
                note_number=note.note_number,
                title=note.title,
                configuration_json=dict(note.configuration_json),
            )
            session.add(existing)
            session.flush()
            notes_created += 1
        note_map[note.id] = existing.id

    mappings_created = 0
    source_rules = session.scalars(
        select(MappingRule).where(MappingRule.year_id == from_year_id)
    ).all()
    for rule in source_rules:
        target_note_id = note_map.get(rule.target_note_id)
        if target_note_id is None:
            continue
        existing_rule = session.scalar(
            select(MappingRule).where(
                MappingRule.year_id == to_year_id,
                MappingRule.account_code == rule.account_code,
                MappingRule.target_note_id == target_note_id,
            )
        )
        if existing_rule is not None:
            continue
        session.add(
            MappingRule(
                year_id=to_year_id,
                rule_key=f"{rule.account_code}->{target_note_id}",
                account_code=rule.account_code,
                target_note_id=target_note_id,
                mapping_type=rule.mapping_type,
            )
        )
        mappings_created += 1
    session.flush()
    return CarryForwardResult(notes_created=notes_created, mappings_created=mappings_created)


__all__ = ["unknown_accounts", "carry_forward_mappings", "CarryForwardResult", "CarryForwardError"]
