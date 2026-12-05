"""Statement/note template pack model (booklet 3 §3, B1-01; ADR-038).

A *pack* is versioned, company-specific data that drives the generic engine:
which statements exist, their rows and order, the internal→printed note map,
and each note's table kind (K1–K9) and data source (L/D/M/B/X). No company
name, account code, or heading lives in source code — only here, in packs/
and the database (booklet 2 ب‌1, enforced by ``tests/test_pack_generality.py``).

This module is pure domain: it parses and validates a pack JSON into typed
dataclasses with no persistence and no financial guesswork. Loading a pack into
a year's NoteDefinition/MappingRule rows is a service concern (B1-05+).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Table kinds (booklet 3 §3). K1 simple composition … K9 multi-year/restatement.
TABLE_KINDS = frozenset({"K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9"})
# Data sources: L ledger, D derived, M documented manual, B budget, X text library.
DATA_SOURCES = frozenset({"L", "D", "M", "B", "X"})
STATEMENT_TYPES = frozenset({"BS", "IS", "CF", "EQ"})


class PackError(ValueError):
    """Raised when a pack is structurally invalid (never silently coerced)."""


@dataclass(frozen=True)
class NoteRef:
    """One statement row's note identity: internal id + printed number (K-4)."""

    internal: str
    printed: str


@dataclass(frozen=True)
class StatementRow:
    """A statement line: label, order, optional note ref, and sum role."""

    order: int
    label: str
    note: NoteRef | None = None
    is_total: bool = False
    # For a total row: the internal note ids it sums (display-line rounding unit).
    sums: tuple[str, ...] = ()


@dataclass(frozen=True)
class StatementTemplate:
    """A statement's layout: rows, order, and the period columns it presents."""

    statement: str
    title: str
    rows: tuple[StatementRow, ...]
    periods: tuple[str, ...] = ("current", "prior_restatement", "prior_opening")

    def note_ids(self) -> tuple[str, ...]:
        return tuple(r.note.internal for r in self.rows if r.note is not None)


@dataclass(frozen=True)
class NoteSpec:
    """A note's table definition: kind, source, and its display lines.

    ``lines`` are the display-line labels (the rounding unit, K-2). Each line may
    carry a source hint; the actual account→line grouping is pack data supplied
    by the owner/analyst (never guessed by the engine, booklet §8 rule 11).
    """

    printed: str
    title: str
    kind: str
    source: str
    lines: tuple[str, ...] = ()
    statement: str | None = None
    internal_ids: tuple[str, ...] = ()
    # Optional display-line grouping for row-unit notes (ADR-045): level +
    # prefix_length + aliases mapping ledger account codes to printed lines.
    display_group: dict[str, Any] | None = None


@dataclass(frozen=True)
class Pack:
    """A validated template pack: identity, statements, notes, internal→printed."""

    pack_id: str
    version: str
    company_label: str
    statements: tuple[StatementTemplate, ...]
    notes: tuple[NoteSpec, ...]
    internal_to_printed: dict[str, str] = field(default_factory=dict)

    def note_by_printed(self, printed: str) -> NoteSpec | None:
        return next((n for n in self.notes if n.printed == printed), None)

    def statement(self, code: str) -> StatementTemplate | None:
        return next((s for s in self.statements if s.statement == code), None)


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise PackError(msg)


def _parse_note_ref(raw: Any, ctx: str) -> NoteRef | None:
    if raw is None:
        return None
    _require(isinstance(raw, dict), f"{ctx}: note ref must be an object")
    internal = str(raw.get("internal", "")).strip()
    printed = str(raw.get("printed", "")).strip()
    _require(bool(internal) and bool(printed), f"{ctx}: note ref needs internal+printed")
    return NoteRef(internal=internal, printed=printed)


def _parse_statement(raw: dict[str, Any]) -> StatementTemplate:
    code = str(raw.get("statement", "")).strip()
    _require(code in STATEMENT_TYPES, f"statement code {code!r} not in {sorted(STATEMENT_TYPES)}")
    title = str(raw.get("title", "")).strip()
    _require(bool(title), f"statement {code}: title required")
    rows: list[StatementRow] = []
    seen_orders: set[int] = set()
    for i, r in enumerate(raw.get("rows", [])):
        _require(isinstance(r, dict), f"statement {code} row {i}: must be an object")
        order = int(r.get("order", i))
        _require(order not in seen_orders, f"statement {code}: duplicate row order {order}")
        seen_orders.add(order)
        label = str(r.get("label", "")).strip()
        _require(bool(label), f"statement {code} row {order}: label required")
        rows.append(
            StatementRow(
                order=order,
                label=label,
                note=_parse_note_ref(r.get("note"), f"statement {code} row {order}"),
                is_total=bool(r.get("is_total", False)),
                sums=tuple(str(x) for x in r.get("sums", [])),
            )
        )
    _require(bool(rows), f"statement {code}: at least one row required")
    rows.sort(key=lambda x: x.order)
    periods = tuple(
        str(p) for p in raw.get("periods", ("current", "prior_restatement", "prior_opening"))
    )
    return StatementTemplate(statement=code, title=title, rows=tuple(rows), periods=periods)


def _parse_note(raw: dict[str, Any]) -> NoteSpec:
    printed = str(raw.get("printed", "")).strip()
    _require(bool(printed), "note: printed number required")
    title = str(raw.get("title", "")).strip()
    _require(bool(title), f"note {printed}: title required")
    kind = str(raw.get("kind", "")).strip()
    _require(kind in TABLE_KINDS, f"note {printed}: kind {kind!r} not in {sorted(TABLE_KINDS)}")
    source = str(raw.get("source", "")).strip()
    _require(
        source in DATA_SOURCES, f"note {printed}: source {source!r} not in {sorted(DATA_SOURCES)}"
    )
    statement = raw.get("statement")
    if statement is not None:
        statement = str(statement).strip()
        _require(statement in STATEMENT_TYPES, f"note {printed}: bad statement {statement!r}")
    display_group = raw.get("display_group")
    if display_group is not None:
        from aram_backend.domain.display_group import (
            DisplayGroupError,
            parse_display_grouping,
        )

        try:
            parse_display_grouping(display_group)
        except DisplayGroupError as exc:
            raise PackError(f"note {printed}: {exc}") from exc
    return NoteSpec(
        printed=printed,
        title=title,
        kind=kind,
        source=source,
        lines=tuple(str(x) for x in raw.get("lines", [])),
        statement=statement,
        internal_ids=tuple(str(x) for x in raw.get("internal_ids", [])),
        display_group=display_group,
    )


def parse_pack(data: dict[str, Any]) -> Pack:
    """Validate a pack dict into a typed :class:`Pack` (raises PackError)."""
    _require(isinstance(data, dict), "pack must be a JSON object")
    pack_id = str(data.get("pack_id", "")).strip()
    version = str(data.get("version", "")).strip()
    company_label = str(data.get("company_label", "")).strip()
    _require(bool(pack_id), "pack_id required")
    _require(bool(version), "version required")
    _require(bool(company_label), "company_label required (display only, from pack)")
    statements = tuple(_parse_statement(s) for s in data.get("statements", []))
    _require(bool(statements), "pack needs at least one statement")
    codes = [s.statement for s in statements]
    _require(len(codes) == len(set(codes)), "duplicate statement code in pack")
    notes = tuple(_parse_note(n) for n in data.get("notes", []))
    printed = [n.printed for n in notes]
    _require(len(printed) == len(set(printed)), "duplicate printed note number in pack")
    imap_raw = data.get("internal_to_printed", {})
    _require(isinstance(imap_raw, dict), "internal_to_printed must be an object")
    imap = {str(k).strip(): str(v).strip() for k, v in imap_raw.items()}
    # Every internal id referenced by a statement must resolve to a printed note.
    for st in statements:
        for nid in st.note_ids():
            _require(
                nid in imap,
                f"statement {st.statement}: internal {nid!r} missing from internal_to_printed",
            )
    return Pack(
        pack_id=pack_id,
        version=version,
        company_label=company_label,
        statements=statements,
        notes=notes,
        internal_to_printed=imap,
    )


def load_pack(path: str | Path) -> Pack:
    """Load and validate a pack JSON file from disk (read-only)."""
    p = Path(path)
    if not p.exists():
        raise PackError(f"pack file not found: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PackError(f"pack {p.name}: invalid JSON: {exc}") from exc
    return parse_pack(data)


__all__ = [
    "PackError",
    "NoteRef",
    "StatementRow",
    "StatementTemplate",
    "NoteSpec",
    "Pack",
    "parse_pack",
    "load_pack",
    "TABLE_KINDS",
    "DATA_SOURCES",
    "STATEMENT_TYPES",
]
