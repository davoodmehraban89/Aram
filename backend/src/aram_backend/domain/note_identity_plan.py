"""Pure proposed numbering contract; not yet wired to persistence or the UI.

Identity is opaque and immutable. Numbers and sibling order are presentation.
Every plan is a new value: earlier revisions are never edited in place.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

Policy = Literal["preserve", "renumber"]


class IdentityPlanError(ValueError):
    pass


@dataclass(frozen=True)
class IdentityNote:
    identity: str
    number: str
    title: str
    position: int
    parent: str | None = None
    revision: int = 1
    deleted: bool = False


@dataclass(frozen=True)
class BoundReference:
    """Mapping or parsed note() call, already bound to a logical destination."""

    source: str
    target: str
    kind: Literal["mapping", "formula"]


@dataclass(frozen=True)
class NumberChange:
    identity: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class IdentityPlan:
    notes: tuple[IdentityNote, ...]
    references: tuple[BoundReference, ...]
    changes: tuple[NumberChange, ...]


def validate(notes: tuple[IdentityNote, ...]) -> None:
    by_id = {note.identity: note for note in notes}
    if len(by_id) != len(notes) or any(not note.identity for note in notes):
        raise IdentityPlanError("identities must be nonempty and unique")
    printed: set[tuple[str | None, str]] = set()
    positions: set[tuple[str | None, int]] = set()
    for note in notes:
        if note.revision < 1 or note.position < 0:
            raise IdentityPlanError("revision/position out of range")
        if note.deleted:
            continue
        if not note.number.strip() or not note.title.strip():
            raise IdentityPlanError("active number/title required")
        if note.parent is not None:
            parent = by_id.get(note.parent)
            if parent is None or parent.deleted or parent.parent is not None:
                raise IdentityPlanError("subnote requires an active root parent")
        key = (note.parent, note.number)
        position = (note.parent, note.position)
        if key in printed or position in positions:
            raise IdentityPlanError("duplicate sibling number or position")
        printed.add(key)
        positions.add(position)


def _plan(
    before: tuple[IdentityNote, ...],
    after: tuple[IdentityNote, ...],
    references: tuple[BoundReference, ...],
) -> IdentityPlan:
    validate(after)
    active = {note.identity for note in after if not note.deleted}
    if any(ref.target not in active for ref in references):
        raise IdentityPlanError("unresolved inbound mapping/formula reference")
    old = {note.identity: note for note in before}
    retained = []
    changes = []
    for note in after:
        previous = old.get(note.identity)
        if previous is not None and previous != note:
            note = replace(note, revision=previous.revision + 1)
        retained.append(note)
        old_number = previous.number if previous is not None and not previous.deleted else None
        new_number = note.number if not note.deleted else None
        if old_number != new_number:
            changes.append(NumberChange(note.identity, old_number, new_number))
    return IdentityPlan(tuple(retained), references, tuple(changes))


def _ordered(notes: tuple[IdentityNote, ...], parent: str | None) -> list[IdentityNote]:
    return sorted(
        (note for note in notes if note.parent == parent and not note.deleted),
        key=lambda note: note.position,
    )


def _numbered(notes: list[IdentityNote], policy: Policy) -> dict[str, IdentityNote]:
    if policy not in {"preserve", "renumber"}:
        raise IdentityPlanError("choose preserve or renumber explicitly")
    return {
        note.identity: replace(
            note, position=index, number=str(index + 1) if policy == "renumber" else note.number
        )
        for index, note in enumerate(notes)
    }


def insert_after(
    notes: tuple[IdentityNote, ...],
    new: IdentityNote,
    after_identity: str | None,
    policy: Policy,
    references: tuple[BoundReference, ...] = (),
) -> IdentityPlan:
    validate(notes)
    if new.deleted or new.revision != 1 or any(n.identity == new.identity for n in notes):
        raise IdentityPlanError("insert requires a new active identity/revision")
    siblings = _ordered(notes, new.parent)
    index = 0
    if after_identity is not None:
        indexes = [i for i, note in enumerate(siblings) if note.identity == after_identity]
        if not indexes:
            raise IdentityPlanError("insert anchor must be an active sibling")
        index = indexes[0] + 1
    siblings.insert(index, new)
    updates = _numbered(siblings, policy)
    after = tuple(updates.get(note.identity, note) for note in notes) + (updates[new.identity],)
    return _plan(notes, after, references)


def delete_note(
    notes: tuple[IdentityNote, ...],
    identity: str,
    policy: Policy,
    references: tuple[BoundReference, ...] = (),
) -> IdentityPlan:
    validate(notes)
    target = next((note for note in notes if note.identity == identity and not note.deleted), None)
    if target is None:
        raise IdentityPlanError("active delete target not found")
    if any(note.parent == identity and not note.deleted for note in notes):
        raise IdentityPlanError("delete children explicitly before parent")
    updates = _numbered(
        [note for note in _ordered(notes, target.parent) if note.identity != identity], policy
    )
    after = tuple(
        replace(note, deleted=True)
        if note.identity == identity
        else updates.get(note.identity, note)
        for note in notes
    )
    return _plan(notes, after, references)
