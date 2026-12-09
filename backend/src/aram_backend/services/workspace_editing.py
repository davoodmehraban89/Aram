"""Atomic draft-sidecar commands; no default financial runtime cutover or API."""

from __future__ import annotations

from dataclasses import asdict, replace
from hashlib import sha256
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from aram_backend.domain.workspace_plan import Change, _encode, _object
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    WorkspaceCommand,
    WorkspaceHead,
    WorkspaceIdentity,
    WorkspaceRevision,
)
from aram_backend.services.workspace_identity import (
    canonical,
    lock_capture,
    read_source,
    reconstruct,
)
from aram_backend.services.workspace_preview import preview_revision


class WorkspaceEditError(ValueError):
    pass


def apply_change(
    engine: Engine,
    year_id: int,
    revision: int,
    digest: str,
    actor: str,
    request_key: str,
    change: Change,
) -> dict[str, Any]:
    """Trusted service caller supplies authenticated actor; not a client API.

    Retry identity is scoped to actor/year. Live source check and head CAS occur
    under capture locks through commit. Only the immutable draft sidecar changes;
    legacy writers remain live afterward, so this is NOT all-writer activation.
    """
    if not actor.strip() or not request_key.strip() or len(actor) > 128 or len(request_key) > 128:
        raise WorkspaceEditError("actor and request key are required and limited to128 characters")
    command_hash = sha256(
        canonical(
            {"year": year_id, "revision": revision, "digest": digest, "change": asdict(change)}
        ).encode()
    ).hexdigest()
    with engine.connect() as connection, connection.begin():
        lock_capture(connection)
        with Session(bind=connection, expire_on_commit=False) as session:
            prior = session.get(WorkspaceCommand, (year_id, actor, request_key))
            if prior:
                if prior.command_hash != command_hash:
                    raise WorkspaceEditError("request key already used for a different command")
                return reconstruct(session, year_id, prior.revision)
            year = session.get(FiscalYear, year_id)
            if year is None or year.status != FiscalYearStatus.DRAFT:
                raise WorkspaceEditError("draft editing requires a Draft fiscal year")
            head = session.get(WorkspaceHead, year_id)
            if head is None or head.revision != revision:
                raise WorkspaceEditError("stale workspace revision")
            stored = session.get(WorkspaceRevision, (year_id, revision))
            if stored is None or stored.digest != digest:
                raise WorkspaceEditError("workspace digest differs")
            _, _, fingerprint = read_source(session, year_id)
            if fingerprint != stored.source_fingerprint:
                raise WorkspaceEditError("live source changed; reconcile before editing")
            if {"statement", "section"} & _object(change.configuration_patch).keys():
                raise WorkspaceEditError(
                    "use typed statement/section fields, not configuration patch"
                )
            proposed = preview_revision(session, year_id, revision, digest, change)
            if proposed.blockers:
                raise WorkspaceEditError(
                    "dependent child/formula/mapping blocks deletion: "
                    + canonical(asdict(proposed))
                )
            notes = []
            for note in proposed.proposed.notes:
                configuration = _object(note.configuration)
                configuration.update(statement=note.statement, section=note.section)
                notes.append(replace(note, configuration=_encode(configuration)))
            graph = replace(proposed.proposed, revision=revision + 1, notes=tuple(notes))
            registry = set(
                session.scalars(
                    select(WorkspaceIdentity.id).where(WorkspaceIdentity.year_id == year_id)
                )
            )
            for note in graph.notes:
                if note.id not in registry:
                    session.add(
                        WorkspaceIdentity(id=note.id, year_id=year_id, kind="note", legacy_id=None)
                    )
            document = reconstruct(session, year_id, revision)["document"]
            document["editor_graph"] = asdict(graph)
            encoded = canonical(document)
            session.add(
                WorkspaceRevision(
                    year_id=year_id,
                    revision=revision + 1,
                    source_fingerprint=fingerprint,
                    digest=sha256(encoded.encode()).hexdigest(),
                    document=encoded,
                )
            )
            head.revision = revision + 1
            # No ORM relationship links the receipt mapper; flush its FK parent
            # explicitly while retaining the same outer atomic transaction.
            session.flush()
            session.add(
                WorkspaceCommand(
                    year_id=year_id,
                    actor=actor,
                    request_key=request_key,
                    command_hash=command_hash,
                    revision=revision + 1,
                )
            )
            session.flush()
            return reconstruct(session, year_id, revision + 1)
