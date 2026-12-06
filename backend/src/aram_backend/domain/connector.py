"""Declarative template connector (booklet 3.1 §3 P7).

A new company is onboarded by *data*, never by code: a connector is the
`aram.connector/v1` document that maps an external chart of accounts and note
layout onto the generic engine's vocabulary (statement kinds, note kinds, data
sources, internal → printed note ids), and emits an `aram.pack/v1` pack.

Rules that make this safe to run unattended:

* **Every mapping must be declared.** An external account or note the connector
  does not map is a hard error naming it. There is no fuzzy matching, no "closest"
  note, and no silent drop — an unmapped line would otherwise print a wrong
  statement (§8 rule 13, missing is not zero).
* **The pack is validated by the engine's own parser** before it is returned, so
  a connector can never produce something the engine refuses.
* **No company constant in source.** The connector file carries the company label,
  statement titles and note titles; this module is purely mechanical.
* **Refuse to guess the note map.** An internal note id used by a statement row but
  absent from `internal_to_printed` raises rather than defaulting to identity —
  the internal/printed distinction is exactly where a real report goes wrong (K-4).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aram_backend.domain.pack import (
    DATA_SOURCES,
    STATEMENT_TYPES,
    TABLE_KINDS,
    Pack,
    parse_pack,
)

CONNECTOR_SCHEMA = "aram.connector/v1"


class ConnectorError(ValueError):
    """Raised when a connector document is invalid or cannot be applied."""


@dataclass(frozen=True)
class ConnectorNote:
    """One external note mapped onto a printed note."""

    external_id: str
    printed: str
    title: str
    kind: str
    source: str
    statement: str | None
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Connector:
    """A validated connector: external vocabulary + its mapping tables."""

    connector_id: str
    version: str
    company_label: str
    account_tag_prefix: str
    notes: tuple[ConnectorNote, ...]
    internal_to_printed: dict[str, str]
    statements: tuple[dict[str, Any], ...]


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ConnectorError(msg)


def _as_mapping(raw: Any, field: str) -> dict[str, str]:
    _require(isinstance(raw, dict), f"connector: {field} must be an object")
    out: dict[str, str] = {}
    for key, value in raw.items():
        k = str(key).strip()
        v = str(value).strip()
        _require(
            bool(k) and bool(v), f"connector: {field} entry {key!r} must map to a non-empty id"
        )
        out[k] = v
    return out


def parse_connector(data: dict[str, Any]) -> Connector:
    """Validate a connector document (never coerced, never partially applied)."""
    _require(isinstance(data, dict), "connector: document must be an object")
    schema = str(data.get("schema", "")).strip()
    _require(
        schema == CONNECTOR_SCHEMA,
        f"connector: schema must be {CONNECTOR_SCHEMA!r}, got {schema!r}",
    )
    connector_id = str(data.get("connector_id", "")).strip()
    _require(bool(connector_id), "connector: connector_id required")
    version = str(data.get("version", "")).strip()
    _require(bool(version), "connector: version required")
    company_label = str(data.get("company_label", "")).strip()
    _require(bool(company_label), "connector: company_label required")
    account_tag_prefix = str(data.get("account_tag_prefix", "")).strip()

    raw_notes = data.get("notes")
    _require(
        isinstance(raw_notes, list) and bool(raw_notes), "connector: notes must be a non-empty list"
    )
    if not isinstance(raw_notes, list):  # pragma: no cover - _require already raised
        raise ConnectorError("connector: notes must be a non-empty list")
    notes: list[ConnectorNote] = []
    seen_external: set[str] = set()
    seen_printed: set[str] = set()
    for item in raw_notes:
        _require(isinstance(item, dict), "connector: every note must be an object")
        external_id = str(item.get("external_id", "")).strip()
        _require(bool(external_id), "connector: note external_id required")
        _require(
            external_id not in seen_external, f"connector: duplicate external note {external_id!r}"
        )
        seen_external.add(external_id)
        printed = str(item.get("printed", "")).strip()
        _require(bool(printed), f"connector: note {external_id}: printed number required")
        _require(
            printed not in seen_printed,
            f"connector: printed note {printed!r} declared twice",
        )
        seen_printed.add(printed)
        title = str(item.get("title", "")).strip()
        _require(bool(title), f"connector: note {external_id}: title required")
        kind = str(item.get("kind", "")).strip()
        _require(
            kind in TABLE_KINDS,
            f"connector: note {external_id}: kind {kind!r} not in {sorted(TABLE_KINDS)}",
        )
        source = str(item.get("source", "")).strip()
        _require(
            source in DATA_SOURCES,
            f"connector: note {external_id}: source {source!r} not in {sorted(DATA_SOURCES)}",
        )
        statement = item.get("statement")
        statement_value: str | None
        if statement is None:
            statement_value = None
        else:
            statement_value = str(statement).strip()
            _require(
                statement_value in STATEMENT_TYPES,
                f"connector: note {external_id}: statement {statement_value!r} "
                f"not in {sorted(STATEMENT_TYPES)}",
            )
        raw_lines = item.get("lines", [])
        _require(
            isinstance(raw_lines, list), f"connector: note {external_id}: lines must be a list"
        )
        lines = tuple(str(line).strip() for line in raw_lines)
        _require(
            all(lines),
            f"connector: note {external_id}: lines must be non-empty strings",
        )
        notes.append(
            ConnectorNote(
                external_id=external_id,
                printed=printed,
                title=title,
                kind=kind,
                source=source,
                statement=statement_value,
                lines=lines,
            )
        )

    internal_to_printed = _as_mapping(data.get("internal_to_printed", {}), "internal_to_printed")
    _require(
        bool(internal_to_printed),
        "connector: internal_to_printed required (an identity map must be written out, never assumed)",
    )

    raw_statements = data.get("statements", [])
    _require(
        isinstance(raw_statements, list) and bool(raw_statements),
        "connector: statements must be a non-empty list",
    )
    statements: list[dict[str, Any]] = []
    for stmt in raw_statements:
        _require(isinstance(stmt, dict), "connector: every statement must be an object")
        code = str(stmt.get("statement", "")).strip()
        _require(
            code in STATEMENT_TYPES,
            f"connector: statement code {code!r} not in {sorted(STATEMENT_TYPES)}",
        )
        statements.append(dict(stmt))

    # Refuse to guess the note map: every internal id a statement row prints must
    # be declared, and every declared target must exist as a printed note.
    for stmt in statements:
        for row in stmt.get("rows", []):
            _require(isinstance(row, dict), "connector: every statement row must be an object")
            note_ref = row.get("note")
            if note_ref is None:
                continue
            _require(
                isinstance(note_ref, dict),
                "connector: row note must be an {internal, printed} object",
            )
            internal = str(note_ref.get("internal", "")).strip()
            printed = str(note_ref.get("printed", "")).strip()
            _require(
                bool(internal) and bool(printed), "connector: row note needs internal and printed"
            )
            _require(
                internal in internal_to_printed,
                f"connector: statement row uses internal note {internal!r} absent from "
                "internal_to_printed — declare it, never assume identity",
            )
            _require(
                internal_to_printed[internal] == printed,
                f"connector: statement row prints note {printed!r} but internal_to_printed "
                f"maps {internal!r} to {internal_to_printed[internal]!r}",
            )
            _require(
                printed in seen_printed,
                f"connector: statement row prints note {printed!r} that no note declares",
            )

    return Connector(
        connector_id=connector_id,
        version=version,
        company_label=company_label,
        account_tag_prefix=account_tag_prefix,
        notes=tuple(notes),
        internal_to_printed=internal_to_printed,
        statements=tuple(statements),
    )


def load_connector(path: str | Path) -> Connector:
    """Read and validate a connector document from JSON."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:  # pragma: no cover - message only
        raise ConnectorError(f"connector {path}: invalid JSON: {exc}") from exc
    return parse_connector(data)


def to_pack(connector: Connector, *, pack_id: str, version: str) -> Pack:
    """Emit a validated `aram.pack/v1` pack from a connector (engine-validated)."""
    _require(bool(pack_id.strip()), "connector: pack_id required")
    _require(bool(version.strip()), "connector: pack version required")
    pack_doc: dict[str, Any] = {
        "schema": "aram.pack/v1",
        "pack_id": pack_id,
        "version": version,
        "company_label": connector.company_label,
        "statements": [dict(stmt) for stmt in connector.statements],
        "notes": [
            {
                "printed": note.printed,
                "title": note.title,
                "kind": note.kind,
                "source": note.source,
                **({"statement": note.statement} if note.statement else {}),
                "internal_ids": [note.external_id],
                "lines": list(note.lines),
            }
            for note in connector.notes
        ],
        "internal_to_printed": dict(connector.internal_to_printed),
    }
    # The engine's own parser is the final authority on what a pack may contain.
    try:
        return parse_pack(pack_doc)
    except Exception as exc:  # noqa: BLE001 - re-raised as a connector error
        raise ConnectorError(
            f"connector {connector.connector_id}: emitted pack is invalid: {exc}"
        ) from exc


__all__ = [
    "CONNECTOR_SCHEMA",
    "Connector",
    "ConnectorError",
    "ConnectorNote",
    "load_connector",
    "parse_connector",
    "to_pack",
]
