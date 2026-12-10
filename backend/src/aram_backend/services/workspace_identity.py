"""Additive, draft-only capture. Owns its transaction; never changes legacy data."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Engine, Text, cast, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from aram_backend.domain.formula_bindings import BoundFormula, Target, load_binding, store_binding
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    MappingRule,
    WorkspaceHead,
    WorkspaceIdentity,
    WorkspaceRevision,
)
from aram_backend.services.legacy_identity_probe import (
    LegacySnapshot,
    bind_legacy_snapshot,
    read_legacy_snapshot,
)


def canonical(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def capture(engine: Engine, year_id: int) -> dict[str, Any]:
    """Fresh transaction locks writers only while capturing, NOT a cutover fence.

    Repeated source fingerprints return the same revision/UUIDs. Unknown config
    keys and every old version survive; no grouping by printable number/title.
    """
    with engine.connect() as connection:
        with connection.begin():
            lock_capture(connection)
            with Session(bind=connection, expire_on_commit=False) as session:
                year = session.get(FiscalYear, year_id)
                if year is None or year.status != FiscalYearStatus.DRAFT:
                    raise ValueError("capture requires a Draft fiscal year")
                snapshot, source, fingerprint = read_source(session, year_id)
                mappings = source["mappings"]
                head = session.get(WorkspaceHead, year_id)
                old = session.get(WorkspaceRevision, (year_id, head.revision)) if head else None
                if old and old.source_fingerprint == fingerprint:
                    return reconstruct(session, year_id, old.revision)
                if old and ({"editor_graph", "workbook"} & json.loads(old.document).keys()):
                    raise ValueError(
                        "live source changed after draft edits; explicit reconciliation required"
                    )
                registry = {
                    (item.kind, item.legacy_id): item.id
                    for item in session.scalars(
                        select(WorkspaceIdentity).where(WorkspaceIdentity.year_id == year_id)
                    )
                }

                def identity(kind: str, legacy_id: int) -> str:
                    key = kind, legacy_id
                    if key not in registry:
                        registry[key] = str(uuid4())
                        session.add(
                            WorkspaceIdentity(
                                id=registry[key], year_id=year_id, kind=kind, legacy_id=legacy_id
                            )
                        )
                    return registry[key]

                handles = {
                    f"legacy-{kind}:{legacy_id}": uuid
                    for (kind, legacy_id), uuid in registry.items()
                    if legacy_id is not None
                }
                for note in snapshot.notes:
                    handles[note.identity] = identity("note", note.legacy_id)
                    for row in note.rows:
                        handles[row.identity] = identity("row", int(row.identity.split(":")[1]))
                for mapping in mappings:
                    handles[f"legacy-mapping:{mapping['id']}"] = identity("mapping", mapping["id"])
                diagnostics: list[dict[str, Any]] = []
                previous = {}
                if old:
                    prior = json.loads(old.document)
                    reverse = {uuid: handle for handle, uuid in prior["identities"].items()}
                    previous = {
                        reverse[key]: remap_binding(value, reverse)
                        for key, value in prior["decisions"].items()
                    }
                bindings = bind_legacy_snapshot(
                    snapshot, previous=previous, diagnostics=diagnostics
                )
                document = {
                    "format": 2,
                    "year_id": year_id,
                    "source": source,
                    "identities": handles,
                    "bindings": {
                        handles[key]: store_binding(remap_binding(store_binding(value), handles))
                        for key, value in bindings.items()
                    },
                    # Last verified decisions survive unresolved/missing targets.
                    # Only validated current bindings may be evaluated.
                    "decisions": {
                        handles[key]: store_binding(remap_binding(store_binding(value), handles))
                        for key, value in {**previous, **bindings}.items()
                    },
                    "diagnostics": diagnostics,
                    "mode": "draft",
                }
                encoded = canonical(document)
                revision = head.revision + 1 if head else 1
                session.add(
                    WorkspaceRevision(
                        year_id=year_id,
                        revision=revision,
                        source_fingerprint=fingerprint,
                        document=encoded,
                        digest=sha256(encoded.encode()).hexdigest(),
                    )
                )
                if head:
                    head.revision = revision
                else:
                    session.add(WorkspaceHead(year_id=year_id, revision=revision, mode="draft"))
                session.flush()
                return reconstruct(session, year_id, revision)


def reconstruct(session: Session, year_id: int, revision: int) -> dict[str, Any]:
    stored = session.get(WorkspaceRevision, (year_id, revision))
    if stored is None:
        raise ValueError("workspace revision not found in this year")
    if sha256(stored.document.encode()).hexdigest() != stored.digest:
        raise ValueError("workspace revision digest mismatch")
    document = json.loads(stored.document)
    if document["year_id"] != year_id:
        raise ValueError("workspace revision year mismatch")
    identities = document["identities"]
    registry = {
        item.id: (item.kind, item.legacy_id)
        for item in session.scalars(
            select(WorkspaceIdentity).where(WorkspaceIdentity.year_id == year_id)
        )
    }
    for handle, uuid in identities.items():
        kind, legacy_id = handle.removeprefix("legacy-").split(":")
        if registry.get(uuid) != (kind, int(legacy_id)):
            raise ValueError("workspace identity is outside this year or kind differs")
    owners = {
        identities[row["identity"]]: identities[note["identity"]]
        for note in document["source"]["notes"]
        for row in note["rows"]
    }
    expressions = {
        identities[row["identity"]]: row["expression"]
        for note in document["source"]["notes"]
        for row in note["rows"]
    }
    if document["source"]["year_id"] != year_id:
        raise ValueError("workspace source year mismatch")
    for uuid, data in document["bindings"].items():
        bound = load_binding(data)
        if uuid not in owners or bound.expression != expressions[uuid]:
            raise ValueError("workspace binding source mismatch")
        for call in bound.calls:
            if owners.get(call.target.row) != call.target.note:
                raise ValueError("workspace binding target ownership mismatch")
    if "editor_graph" in document:
        from aram_backend.domain.workspace_plan import load_graph

        graph = load_graph(document["editor_graph"])
        if graph.year_id != year_id or graph.revision != revision:
            raise ValueError("editor graph year/revision mismatch")
        active_rows = {row for note in graph.notes for row in note.rows}
        for note in graph.notes:
            if registry.get(note.id, (None, None))[0] != "note":
                raise ValueError("editor note identity is outside this year")
            if any(owners.get(row) != note.id for row in note.rows):
                raise ValueError("editor row ownership mismatch")
        expected = sorted(
            (row, call.target.note, call.target.row)
            for row, data in document["bindings"].items()
            if row in active_rows
            for call in load_binding(data).calls
        )
        if (
            sorted((d.source_row, d.target_note, d.target_row) for d in graph.dependencies)
            != expected
        ):
            raise ValueError("editor dependencies differ from retained bindings")
        expected_mappings = sorted(
            (
                identities[f"legacy-mapping:{m['id']}"],
                identities[f"legacy-note:{m['target_note_id']}"],
            )
            for m in document["source"]["mappings"]
        )
        if sorted((m.id, m.target_note) for m in graph.mappings) != expected_mappings:
            raise ValueError("editor mappings differ from retained source")
    if "workbook" in document:
        from aram_backend.services.workspace_import import validate_payload

        validate_payload(session, year_id, document["workbook"])
    return {"revision": revision, "digest": stored.digest, "document": document}


def remap_binding(data: dict[str, object], identities: dict[str, str]) -> BoundFormula:
    """Translate validated server-owned bindings between legacy and UUID domains."""
    bound = load_binding(data)
    return replace(
        bound,
        calls=tuple(
            replace(call, target=Target(identities[call.target.note], identities[call.target.row]))
            for call in bound.calls
        ),
    )


def lock_capture(connection: Connection) -> None:
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    elif connection.dialect.name == "postgresql":
        # All legacy writes conflict, including writers without row locks.
        # Lock all source tables in one deterministic order before any read.
        from aram_backend.database import Base

        tables = sorted(
            t.name for t in Base.metadata.sorted_tables if not t.name.startswith("workspace_")
        )
        connection.execute(
            text(
                "LOCK TABLE "
                + ", ".join('"' + t + '"' for t in tables)
                + " IN SHARE ROW EXCLUSIVE MODE"
            )
        )
        connection.execute(text("LOCK TABLE workspace_heads IN SHARE ROW EXCLUSIVE MODE"))
    else:
        raise ValueError("unsupported workspace dialect")


def read_source(session: Session, year_id: int) -> tuple[LegacySnapshot, dict[str, Any], str]:
    snapshot = read_legacy_snapshot(session, year_id)
    source = asdict(snapshot)
    mappings = session.scalars(
        select(MappingRule).where(MappingRule.year_id == year_id).order_by(MappingRule.id)
    ).all()
    source["mappings"] = [
        {
            column.name: (
                getattr(item, column.name).isoformat()
                if isinstance(getattr(item, column.name), datetime)
                else getattr(item, column.name)
            )
            for column in MappingRule.__table__.columns
        }
        for item in mappings
    ]
    source["source_epoch"] = _source_epoch(session, year_id)
    fingerprint = sha256(canonical(source).encode()).hexdigest()
    return snapshot, source, fingerprint


def _source_epoch(session: Session, year_id: int) -> str:
    """Hash relevant DB rows, including provenance/version changes at same value.

    JSON is read as text so unknown numeric tokens never round through a driver
    float. This is not an external SourceStore/pack-files attestation.
    """
    from aram_backend.database import Base
    from aram_backend.models import Company, FinancialStatement, SourceDocument, SourceFile

    year = session.get(FiscalYear, year_id)
    assert year is not None
    digest = sha256()
    for table in sorted(Base.metadata.tables.values(), key=lambda item: item.name):
        if table.name.startswith("workspace_") or table.name == "audit_entries":
            continue
        if "year_id" in table.c:
            predicate = table.c.year_id == year_id
        elif table.name == "fiscal_years":
            predicate = table.c.id == year_id
        elif table.name == "companies":
            predicate = Company.id == year.company_id
        elif table.name == "source_files":
            predicate = SourceFile.sha256.in_(
                select(SourceDocument.source_file_hash).where(SourceDocument.year_id == year_id)
            )
        elif table.name == "statement_lines":
            predicate = table.c.statement_id.in_(
                select(FinancialStatement.id).where(FinancialStatement.year_id == year_id)
            )
        else:
            continue
        columns = [
            cast(column, Text) if isinstance(column.type, JSON) else column
            for column in table.columns
        ]
        digest.update(table.name.encode())
        for row in session.execute(
            select(*columns).where(predicate).order_by(*table.primary_key.columns)
        ):
            values = [
                str(value.value)
                if isinstance(value, Enum)
                else str(value)
                if isinstance(value, (Decimal, date))
                else value
                for value in row
            ]
            digest.update(canonical(values).encode())
            digest.update(b"\n")
    return digest.hexdigest()
