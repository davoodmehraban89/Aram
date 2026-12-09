"""Additive, draft-only capture. Owns its transaction; never changes legacy data."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from typing import Any
from uuid import uuid4

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from aram_backend.domain.formula_bindings import load_binding, store_binding
from aram_backend.models import MappingRule, WorkspaceHead, WorkspaceIdentity, WorkspaceRevision
from aram_backend.services.legacy_identity_probe import bind_legacy_snapshot, read_legacy_snapshot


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
            if engine.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            elif engine.dialect.name == "postgresql":
                # All legacy writes conflict, including writers without row locks.
                # Lock all source tables in one deterministic order before any read.
                from aram_backend.database import Base

                tables = sorted(
                    t.name
                    for t in Base.metadata.sorted_tables
                    if not t.name.startswith("workspace_")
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
            with Session(bind=connection, expire_on_commit=False) as session:
                snapshot = read_legacy_snapshot(session, year_id)
                source = asdict(snapshot)
                mappings = session.scalars(
                    select(MappingRule)
                    .where(MappingRule.year_id == year_id)
                    .order_by(MappingRule.id)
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
                fingerprint = sha256(canonical(source).encode()).hexdigest()
                head = session.get(WorkspaceHead, year_id)
                old = session.get(WorkspaceRevision, (year_id, head.revision)) if head else None
                if old and old.source_fingerprint == fingerprint:
                    return reconstruct(session, year_id, old.revision)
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

                handles = {}
                for note in snapshot.notes:
                    handles[note.identity] = identity("note", note.legacy_id)
                    for row in note.rows:
                        handles[row.identity] = identity("row", int(row.identity.split(":")[1]))
                for mapping in mappings:
                    handles[f"legacy-mapping:{mapping.id}"] = identity("mapping", mapping.id)
                diagnostics: list[dict[str, Any]] = []
                # Bindings use legacy handles internally for this draft probe. The
                # persisted registry supplies a stable UUID for every handle.
                previous = {}
                if old:
                    previous = {
                        key: load_binding(value)
                        for key, value in json.loads(old.document)["bindings"].items()
                    }
                bindings = bind_legacy_snapshot(
                    snapshot, previous=previous, diagnostics=diagnostics
                )
                document = {
                    "format": 1,
                    "year_id": year_id,
                    "source": source,
                    "identities": handles,
                    "bindings": {key: store_binding(value) for key, value in bindings.items()},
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
    return {"revision": revision, "digest": stored.digest, "document": document}
