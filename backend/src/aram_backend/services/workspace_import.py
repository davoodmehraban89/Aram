"""Atomic retained draft workbook service; no API/default runtime activation.

Whole-file graph, raw replacement ledger, provenance, UUIDs, revision and replay
receipt commit together. Legacy financial rows and old revisions are untouched.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from aram_backend.domain.formula_bindings import Target, load_binding, store_binding
from aram_backend.domain.workspace_plan import Note, _encode, _object
from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    SourceDocument,
    WorkspaceCommand,
    WorkspaceHead,
    WorkspaceIdentity,
    WorkspaceRevision,
)
from aram_backend.services.source_store import SourceStore
from aram_backend.services.workspace_batch import (
    AccountMapping,
    FormulaRow,
    Snapshot,
    propose_workbook,
)
from aram_backend.services.workspace_identity import (
    canonical,
    lock_capture,
    read_source,
    reconstruct,
)
from aram_backend.services.workspace_preview import retained_graph
from aram_backend.services.workspace_workbook import read_workbook


def read_import_snapshot(
    session: Session, *, company_id: int, year_id: int, revision: int, digest: str
) -> Snapshot:
    """Derive scope and every retained object from server records, never client DTOs.

    This function neither acquires nor releases the transaction lock: confirmation
    must call it INSIDE the single locked transaction, not trust an earlier preview.
    """
    if session.new or session.dirty or session.deleted:
        raise ValueError("workbook snapshot requires a clean session")
    year = session.get(FiscalYear, year_id, populate_existing=True)
    if year is None or year.company_id != company_id or year.status != FiscalYearStatus.DRAFT:
        raise ValueError("selected company/year must exist and be Draft")
    head = session.get(WorkspaceHead, year_id, populate_existing=True)
    if head is None or head.mode != "draft" or head.revision != revision:
        raise ValueError("stale or missing workspace head")
    receipt = reconstruct(session, year_id, revision)
    if receipt["digest"] != digest:
        raise ValueError("workspace digest differs")
    stored = session.get(WorkspaceRevision, (year_id, revision), populate_existing=True)
    if stored is None:
        raise ValueError("workspace revision not found")
    _, _, fingerprint = read_source(session, year_id)
    if fingerprint != stored.source_fingerprint:
        raise ValueError("live source changed; reconcile before workbook confirmation")
    document = receipt["document"]
    if "workbook" in document:
        return payload_snapshot(
            document["workbook"], company_id, year_id, year.year, revision, digest, fingerprint
        )
    graph = retained_graph(session, year_id, revision, digest)
    identities = document["identities"]
    source_rows = {
        identities[row["identity"]]: row
        for note in document["source"]["notes"]
        for row in note["rows"]
    }
    rows = []
    for note in graph.notes:
        for identity in note.rows:
            row = source_rows[identity]
            binding = document["bindings"].get(identity)
            rows.append(
                FormulaRow(
                    identity,
                    note.id,
                    row["order"],
                    row["label"],
                    row["expression"],
                    load_binding(binding) if binding is not None else None,
                    row["sorting_rule"],
                )
            )
    mapping_sources = {
        identities[f"legacy-mapping:{row['id']}"]: row for row in document["source"]["mappings"]
    }
    mappings = tuple(
        AccountMapping(
            mapping.id,
            mapping.target_note,
            mapping_sources[mapping.id]["account_code"],
            mapping_sources[mapping.id]["mapping_type"],
        )
        for mapping in graph.mappings
    )
    return Snapshot(
        company_id,
        year_id,
        year.year,
        revision,
        digest,
        fingerprint,
        graph.notes,
        tuple(rows),
        mappings,
        frozenset(code for code, _ in document["source"]["balances"]),
    )


class WorkbookImportError(ValueError):
    """Rejected confirmation; callers must not report a partial import."""


def confirm_workbook(
    engine: Engine,
    *,
    company_id: int,
    year_id: int,
    content: bytes,
    actor: str,
    request_key: str,
    store: SourceStore,
    filename: str | None = None,
) -> dict[str, Any]:
    """One retained draft transaction. Caller supplies authenticated actor/scope.

    No HTTP endpoint or default financial-runtime cutover. Uploaded bytes may
    remain as an unreachable content-addressed blob after rollback; never delete
    a shared hash. Only committed source metadata constitutes retained provenance.
    """
    if filename is not None and (
        not filename
        or len(filename) > 512
        or "/" in filename
        or "\\" in filename
        or not filename.lower().endswith(".xlsx")
    ):
        raise WorkbookImportError("workbook filename must be a safe XLSX basename")
    if not actor.strip() or not request_key.strip() or len(actor) > 128 or len(request_key) > 128:
        raise WorkbookImportError("actor and request key required, maximum128 characters")
    if any(type(value) is not int or value <= 0 for value in (company_id, year_id)):
        raise WorkbookImportError("positive integer selected scope required")
    try:
        wire = read_workbook(content)
    except RecursionError as exc:
        raise WorkbookImportError("workbook nesting exceeds limit") from exc
    if wire.errors:
        raise WorkbookImportError("workbook errors: " + canonical([asdict(e) for e in wire.errors]))
    period = wire.rows("Period")[0]
    command_hash = sha256(
        canonical(
            {
                "kind": "workbook-v1",
                "company": company_id,
                "year": year_id,
                "file": sha256(content).hexdigest(),
            }
        ).encode()
    ).hexdigest()
    with engine.connect() as connection, connection.begin():
        lock_capture(connection)
        with Session(bind=connection, expire_on_commit=False) as session:
            year = session.get(FiscalYear, year_id)
            if year is None or year.company_id != company_id:
                raise WorkbookImportError("selected company/year differs")
            prior = session.get(WorkspaceCommand, (year_id, actor, request_key))
            if prior:
                if prior.command_hash != command_hash:
                    raise WorkbookImportError("request key already used for different content")
                return reconstruct(session, year_id, prior.revision)
            snapshot = read_import_snapshot(
                session,
                company_id=company_id,
                year_id=year_id,
                revision=int(period["base_revision"]),
                digest=period["base_digest"],
            )
            result = propose_workbook(content, snapshot)
            if result.proposal is None:
                raise WorkbookImportError(
                    "workbook errors: " + canonical([asdict(e) for e in result.errors])
                )
            proposal = result.proposal
            before = reconstruct(session, year_id, snapshot.revision)["document"]
            # The file is a multi-sheet workspace source, never mislabeled ledger-only.
            source = register_source_document(
                session,
                year_id=year_id,
                filename=filename or "workspace-" + sha256(content).hexdigest() + ".xlsx",
                document_type="workspace_workbook",
                content=content,
                store=store,
            )
            remap: dict[str, str] = {}
            for kind, values in (
                ("note", proposal.notes),
                ("row", proposal.rows),
                ("mapping", proposal.mappings),
            ):
                for value in values:
                    if value.id.startswith("temp:"):
                        remap[value.id] = str(uuid4())
                        session.add(
                            WorkspaceIdentity(id=remap[value.id], year_id=year_id, kind=kind)
                        )
            session.flush()
            _, live_source, fingerprint = read_source(session, year_id)

            def stable(identity: str) -> str:
                return remap.get(identity, identity)

            notes = [
                asdict(
                    replace(
                        n,
                        configuration=_encode(
                            _object(n.configuration)
                            | {"statement": n.statement, "section": n.section}
                        ),
                        id=stable(n.id),
                        parent=stable(n.parent) if n.parent else None,
                        rows=tuple(stable(r) for r in n.rows),
                    )
                )
                for n in proposal.notes
            ]
            rows = []
            for row in proposal.rows:
                binding = None
                if row.binding:
                    retained = replace(
                        row.binding,
                        calls=tuple(
                            replace(
                                call,
                                target=Target(stable(call.target.note), stable(call.target.row)),
                            )
                            for call in row.binding.calls
                        ),
                    )
                    binding = store_binding(retained)
                rows.append(
                    dict(
                        id=stable(row.id),
                        note=stable(row.note),
                        order=row.order,
                        label=row.label,
                        expression=row.expression,
                        sorting_rule_id=row.sorting_rule_id,
                        binding=binding,
                    )
                )
            mappings = [
                asdict(replace(m, id=stable(m.id), note=stable(m.note))) for m in proposal.mappings
            ]
            old_payload = before.get("workbook", {})
            raw_ledger = old_payload.get("ledger")
            balances = old_payload.get("balances", before["source"]["balances"])
            ledger_origin = old_payload.get("ledger_origin")
            if proposal.ledger_mode == "replace":
                raw_ledger = [
                    {
                        key: str(value) if isinstance(value, Decimal) else value
                        for key, value in asdict(row).items()
                    }
                    for row in proposal.ledger
                ]
                totals: dict[str, dict[str, int]] = {}
                for ledger_record in proposal.ledger:
                    code = (ledger_record.general_code or "") + ledger_record.account_code
                    fields = totals.setdefault(
                        code, {field: 0 for field in ("opening", "debit", "credit", "closing")}
                    )
                    for field in fields:
                        fields[field] += int(getattr(ledger_record, field))
                balances = [
                    (code, [(field, str(value)) for field, value in fields.items()])
                    for code, fields in sorted(totals.items())
                ]
                ledger_origin = source.id
            payload = dict(
                version=1,
                notes=notes,
                rows=rows,
                mappings=mappings,
                balances=balances,
                ledger=raw_ledger,
                ledger_origin=ledger_origin,
                upload=dict(source_document_id=source.id, sha256=source.file_hash),
            )
            document = dict(before, source=live_source, workbook=payload)
            document.pop("editor_graph", None)
            encoded = canonical(document)
            revision = snapshot.revision + 1
            session.add(
                WorkspaceRevision(
                    year_id=year_id,
                    revision=revision,
                    source_fingerprint=fingerprint,
                    document=encoded,
                    digest=sha256(encoded.encode()).hexdigest(),
                )
            )
            head = session.get(WorkspaceHead, year_id)
            assert head is not None
            head.revision = revision
            session.flush()
            session.add(
                WorkspaceCommand(
                    year_id=year_id,
                    actor=actor,
                    request_key=request_key,
                    command_hash=command_hash,
                    revision=revision,
                )
            )
            session.flush()
            return reconstruct(session, year_id, revision)


def payload_snapshot(
    payload: dict[str, Any],
    company: int,
    year: int,
    fiscal: int,
    revision: int,
    digest: str,
    fingerprint: str,
) -> Snapshot:
    if payload.get("version") != 1:
        raise ValueError("unsupported retained workbook payload")
    notes = tuple(Note(**(n | {"rows": tuple(n["rows"])})) for n in payload["notes"])
    rows = tuple(
        FormulaRow(**(r | {"binding": load_binding(r["binding"]) if r["binding"] else None}))
        for r in payload["rows"]
    )
    mappings = tuple(AccountMapping(**m) for m in payload["mappings"])
    return Snapshot(
        company,
        year,
        fiscal,
        revision,
        digest,
        fingerprint,
        notes,
        rows,
        mappings,
        frozenset(code for code, _ in payload["balances"]),
    )


def validate_payload(session: Session, year_id: int, payload: dict[str, Any]) -> None:
    """Verify server-owned retained kinds/ownership/bindings on every reconstruction."""
    snapshot = payload_snapshot(payload, 1, year_id, 1, 1, "", "")
    registry = {
        item.id: item.kind
        for item in session.scalars(
            select(WorkspaceIdentity).where(WorkspaceIdentity.year_id == year_id)
        )
    }
    notes = {n.id: n for n in snapshot.notes}
    rows = {r.id: r for r in snapshot.rows}
    used: set[str] = set()
    for kind, values in (
        ("note", snapshot.notes),
        ("row", snapshot.rows),
        ("mapping", snapshot.mappings),
    ):
        for value in values:
            if value.id in used or registry.get(value.id) != kind:
                raise ValueError("retained workbook identity/kind differs")
            used.add(value.id)
    for note in snapshot.notes:
        if note.parent is not None and (
            note.parent not in notes or notes[note.parent].parent is not None
        ):
            raise ValueError("retained workbook parent differs")
        if set(note.rows) != {r.id for r in snapshot.rows if r.note == note.id}:
            raise ValueError("retained workbook row ownership differs")
    for row in snapshot.rows:
        if row.note not in notes or (
            row.expression and (row.binding is None or row.binding.expression != row.expression)
        ):
            raise ValueError("retained workbook row/binding source differs")
        if row.binding:
            for call in row.binding.calls:
                if call.target.row not in rows or rows[call.target.row].note != call.target.note:
                    raise ValueError("retained workbook binding target differs")
    if any(m.note not in notes or m.account not in snapshot.accounts for m in snapshot.mappings):
        raise ValueError("retained workbook mapping differs")
    upload = payload["upload"]
    source = session.get(SourceDocument, upload["source_document_id"])
    if (
        source is None
        or source.year_id != year_id
        or source.document_type != "workspace_workbook"
        or source.file_hash != upload["sha256"]
    ):
        raise ValueError("retained workbook source differs")


def workbook_context(payload: dict[str, Any], year_id: int) -> dict[str, Any]:
    snapshot = payload_snapshot(payload, 1, year_id, 1, 1, "", "")
    notes = {
        n.id: SimpleNamespace(
            id=n.id,
            year_id=year_id,
            note_number=n.number,
            title=n.title,
            rows=[
                SimpleNamespace(
                    identity=r.id, row_order=r.order, label=r.label, formula_logic=r.expression
                )
                for r in snapshot.rows
                if r.note == n.id
            ],
        )
        for n in snapshot.notes
    }
    return dict(
        notes=notes,
        note_ids={n.id: n.id for n in snapshot.notes},
        owners={r.id: r.note for r in snapshot.rows},
        bindings={r.id: store_binding(r.binding) for r in snapshot.rows if r.binding},
        balances={
            code: SimpleNamespace(**{field: Decimal(value) for field, value in fields})
            for code, fields in payload["balances"]
        },
    )
