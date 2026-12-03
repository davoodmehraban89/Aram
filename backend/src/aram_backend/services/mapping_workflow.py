"""Unknown-account queue and mapping carry-forward (Phase 2, D1/D4).

The queue lists active accounts that have no mapping (C-04); resolving them is
mandatory before approval. Carry-forward copies a prior year's notes + mappings
into a new Draft year so 1403 -> 1404 continuity does not start from scratch.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
)

_ZERO = Decimal(0)


class CarryForwardError(ValueError):
    """Raised when carry-forward is attempted on an invalid state."""


def _latest_balances(session: Session, year_id: int) -> list[LedgerBalance]:
    version = session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )
    if version is None:
        return []
    return list(
        session.scalars(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year_id, LedgerBalance.import_version == version
            )
        ).all()
    )


def unknown_accounts(session: Session, year_id: int) -> list[dict]:
    mapped = {
        r.account_code
        for r in session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all()
    }
    queue = []
    for balance in _latest_balances(session, year_id):
        if balance.account_full_code in mapped:
            continue
        if any(getattr(balance, k) != _ZERO for k in ("opening", "debit", "credit", "closing")):
            queue.append(
                {
                    "account_full_code": balance.account_full_code,
                    "account_name": balance.account_name,
                    "closing": str(balance.closing),
                    "source_row": balance.source_row,
                }
            )
    queue.sort(key=lambda item: item["account_full_code"])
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
        existing = session.scalar(
            select(MappingRule).where(
                MappingRule.year_id == to_year_id,
                MappingRule.account_code == rule.account_code,
                MappingRule.target_note_id == target_note_id,
            )
        )
        if existing is not None:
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
