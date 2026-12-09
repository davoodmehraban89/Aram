"""Pure stage2 draft preview. Not an apply receipt or activation permission."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Literal


class PlanError(ValueError):
    pass


@dataclass(frozen=True)
class Note:
    id: str
    parent: str | None
    position: int
    number: str
    title: str
    statement: str
    section: str
    configuration: str = "{}"
    rows: tuple[str, ...] = ()


@dataclass(frozen=True)
class Dependency:
    source_row: str
    target_note: str
    target_row: str


@dataclass(frozen=True)
class Mapping:
    id: str
    target_note: str


@dataclass(frozen=True)
class Graph:
    year_id: int
    revision: int
    notes: tuple[Note, ...]
    dependencies: tuple[Dependency, ...] = ()
    mappings: tuple[Mapping, ...] = ()


@dataclass(frozen=True)
class Change:
    operation: Literal["insert", "move", "delete", "update"]
    note: str
    parent: str | None = None
    position: int = 0
    inserted: Note | None = None
    number: str | None = None
    title: str | None = None
    statement: str | None = None
    section: str | None = None
    configuration_patch: str = "{}"
    renumber: bool = False


@dataclass(frozen=True)
class AddressChange:
    note: str
    before: tuple[str, ...] | None
    after: tuple[str, ...] | None


@dataclass(frozen=True)
class Blocker:
    kind: Literal["child", "formula", "mapping"]
    identity: str
    target: str


@dataclass(frozen=True)
class Preview:
    proposed: Graph
    addresses: tuple[AddressChange, ...]
    affected_formula_rows: tuple[str, ...]
    affected_mappings: tuple[str, ...]
    blockers: tuple[Blocker, ...] = ()


def _object(encoded: str) -> dict[str, Any]:
    def reject_constant(value: str) -> None:
        raise PlanError(f"non-finite JSON number: {value}")

    value = json.loads(encoded, parse_float=Decimal, parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise PlanError("configuration must be a JSON object")
    return value


def _encode(value: Any) -> str:
    """Serialize parsed JSON decimals as JSON numbers, never through float."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise PlanError("non-finite JSON number")
        return str(value)
    if isinstance(value, dict):
        return (
            "{"
            + ",".join(
                json.dumps(key, ensure_ascii=False) + ":" + _encode(item)
                for key, item in sorted(value.items())
            )
            + "}"
        )
    if isinstance(value, list):
        return "[" + ",".join(_encode(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _compact(notes: dict[str, Note], parent: str | None) -> None:
    siblings = sorted(
        (n for n in notes.values() if n.parent == parent), key=lambda n: (n.position, n.id)
    )
    notes.update({n.id: replace(n, position=i) for i, n in enumerate(siblings)})


def _validate(graph: Graph) -> None:
    if graph.year_id <= 0 or graph.revision <= 0:
        raise PlanError("year and revision must be positive")
    notes = {note.id: note for note in graph.notes}
    rows = {row: note.id for note in graph.notes for row in note.rows}
    if len(notes) != len(graph.notes) or len(rows) != sum(len(n.rows) for n in graph.notes):
        raise PlanError("duplicate stable identity")
    for note in graph.notes:
        if not note.id or note.position < 0 or note.statement not in {"BS", "IS", "CF", "EQ"}:
            raise PlanError("invalid note identity, position or statement")
        _object(note.configuration)
        if note.parent is not None:
            parent = notes.get(note.parent)
            if parent is None or parent.parent is not None or parent.id == note.id:
                raise PlanError("parent must be a root in the same year graph")
            if note.statement != parent.statement or note.section != parent.section:
                raise PlanError("child statement/section must match explicit parent")
    for dependency in graph.dependencies:
        if (
            dependency.source_row not in rows
            or rows.get(dependency.target_row) != dependency.target_note
        ):
            raise PlanError("dependency ownership differs or target is outside this graph")
    if any(mapping.target_note not in notes for mapping in graph.mappings):
        raise PlanError("mapping target is outside this graph")


def _addresses(graph: Graph) -> dict[str, tuple[str, ...]]:
    notes = {note.id: note for note in graph.notes}
    return {
        note.id: (
            (notes[note.parent].number, note.number) if note.parent is not None else (note.number,)
        )
        for note in graph.notes
    }


def preview(graph: Graph, change: Change) -> Preview:
    """Return immutable proposal; never rewrites formulas or guesses allocations.

    Renumbering is explicit. Qualified root/child addresses are tuples, never a
    hyphenated number that could be confused with a literal root display number.
    Apply must check year/revision/digest under the DB lock and replan server-side.
    """
    _validate(graph)
    notes = {note.id: note for note in graph.notes}
    current = notes.get(change.note)
    if change.operation == "insert":
        if current is not None or change.inserted is None or change.inserted.id != change.note:
            raise PlanError("insert requires a new server-owned note identity")
        current = replace(change.inserted, parent=change.parent, position=change.position)
    elif current is None:
        raise PlanError("note is outside this year graph")
    blockers: list[Blocker] = []
    if change.operation == "delete":
        blockers.extend(
            Blocker("child", n.id, current.id) for n in graph.notes if n.parent == current.id
        )
        blockers.extend(
            Blocker("formula", d.source_row, d.target_row)
            for d in graph.dependencies
            if d.target_note == current.id and d.source_row not in current.rows
        )
        blockers.extend(
            Blocker("mapping", m.id, current.id)
            for m in graph.mappings
            if m.target_note == current.id
        )
        if blockers:
            return Preview(graph, (), (), (), tuple(blockers))
        del notes[current.id]
        _compact(notes, current.parent)
    elif change.operation in {"insert", "move", "update"}:
        if change.operation == "move":
            del notes[current.id]
            _compact(notes, current.parent)
            current = replace(current, parent=change.parent, position=change.position)
        if change.operation in {"insert", "move"}:
            siblings = sorted(
                (n for n in notes.values() if n.parent == current.parent and n.id != current.id),
                key=lambda n: (n.position, n.id),
            )
            if current.position < 0 or current.position > len(siblings):
                raise PlanError("insert/move position is outside sibling list")
            siblings.insert(current.position, current)
            notes.update({n.id: replace(n, position=i) for i, n in enumerate(siblings)})
            current = notes[current.id]
        patch = _object(change.configuration_patch)
        if patch:
            configuration = _object(current.configuration)
            configuration.update(patch)
            current = replace(current, configuration=_encode(configuration))
        for field in ("number", "title", "statement", "section"):
            value = getattr(change, field)
            if value is not None:
                current = replace(current, **{field: value})
        notes[current.id] = current
    else:
        raise PlanError("unknown operation")
    if change.renumber:
        # Destination group for insert/move; current group for update/delete.
        # Parent labels may change qualified child addresses, never child numbers.
        siblings = sorted(
            (n for n in notes.values() if n.parent == current.parent),
            key=lambda n: (n.position, n.id),
        )
        notes.update(
            {n.id: replace(n, position=i, number=str(i + 1)) for i, n in enumerate(siblings)}
        )
    keys = [(n.parent, n.number) for n in notes.values() if n.number]
    if len(set(keys)) != len(keys):
        raise PlanError("ambiguous sibling number; explicit reconciliation required")
    retained_rows = {row for n in notes.values() for row in n.rows}
    proposed = replace(
        graph,
        notes=tuple(sorted(notes.values(), key=lambda n: (n.position, n.id))),
        dependencies=tuple(d for d in graph.dependencies if d.source_row in retained_rows),
    )
    _validate(proposed)
    before, after = _addresses(graph), _addresses(proposed)
    changed = {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
    addresses = tuple(
        AddressChange(key, before.get(key), after.get(key)) for key in sorted(changed)
    )
    return Preview(
        proposed,
        addresses,
        tuple(sorted({d.source_row for d in graph.dependencies if d.target_note in changed})),
        tuple(sorted(m.id for m in graph.mappings if m.target_note in changed)),
    )


def load_graph(data: dict[str, Any]) -> Graph:
    """Server-owned retained graph codec; never accept a client graph as apply."""
    graph = Graph(
        data["year_id"],
        data["revision"],
        tuple(Note(**{**item, "rows": tuple(item["rows"])}) for item in data["notes"]),
        tuple(Dependency(**item) for item in data["dependencies"]),
        tuple(Mapping(**item) for item in data["mappings"]),
    )
    _validate(graph)
    return graph
