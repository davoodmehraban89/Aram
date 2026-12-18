"""Shared workbook IO boundary groundwork; no HTTP endpoints are exposed here."""

from __future__ import annotations

import hmac
import json
import os
import secrets
import tempfile
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from aram_backend.services.source_store import SourceStore
from aram_backend.services.workspace_batch import propose_workbook
from aram_backend.services.workspace_identity import lock_capture
from aram_backend.services.workspace_import import (
    WorkbookImportError,
    confirm_workbook,
    read_import_snapshot,
)
from aram_backend.services.workspace_workbook import CellError, read_workbook


def preview_workbook(
    engine: Engine, *, company_id: int, year_id: int, content: bytes
) -> dict[str, Any]:
    """Consistent read-only preview, never an authorization to skip locked replan.

    HTTP caller must authenticate and enforce its selected company/year and byte
    limit. It must retain this hash with exactly the file previewed, not an
    independently mutable client graph or a client-supplied actor.
    """
    digest = sha256(content).hexdigest()

    def rejected(errors: tuple[CellError, ...]) -> dict[str, Any]:
        return dict(can_confirm=False, sha256=digest, errors=[asdict(e) for e in errors])

    try:
        wire = read_workbook(content)
        if wire.errors:
            return rejected(wire.errors)
        period = wire.rows("Period")[0]
        with engine.connect() as connection, connection.begin():
            lock_capture(connection)
            with Session(bind=connection) as session:
                snapshot = read_import_snapshot(
                    session,
                    company_id=company_id,
                    year_id=year_id,
                    revision=int(period["base_revision"]),
                    digest=period["base_digest"],
                )
                result = propose_workbook(content, snapshot)
                if result.proposal is None:
                    return rejected(result.errors)
                proposal = result.proposal
                return dict(
                    can_confirm=True,
                    sha256=digest,
                    errors=[],
                    company_id=company_id,
                    year_id=year_id,
                    base_revision=snapshot.revision,
                    base_digest=snapshot.digest,
                    source_fingerprint=snapshot.source_fingerprint,
                    counts=dict(
                        notes=len(proposal.notes),
                        formula_rows=len(proposal.rows),
                        mappings=len(proposal.mappings),
                        replacement_ledger_rows=len(proposal.ledger),
                    ),
                    ledger_mode=proposal.ledger_mode,
                    changes={
                        name: _changes(old, new)
                        for name, old, new in (
                            ("notes", snapshot.notes, proposal.notes),
                            ("formula_rows", snapshot.rows, proposal.rows),
                            ("mappings", snapshot.mappings, proposal.mappings),
                        )
                    },
                    notes=[
                        dict(
                            id=n.id,
                            parent=n.parent,
                            number=n.number,
                            title=n.title,
                            statement=n.statement,
                            section=n.section,
                        )
                        for n in proposal.notes
                    ],
                    dependencies=[
                        dict(
                            source_row=row.id,
                            target_note=call.target.note,
                            target_row=call.target.row,
                        )
                        for row in proposal.rows
                        if row.binding
                        for call in row.binding.calls
                    ],
                )
    except (ValueError, RecursionError):
        # Do not expose internal source paths, DB identifiers or exception details.
        return rejected(
            (
                CellError(
                    "Period",
                    0,
                    "",
                    "scope_or_freshness",
                    "پیش‌نویس یا منبع دوره تغییر کرده است؛ خروجی تازه بگیرید و دوباره بررسی کنید",
                ),
            )
        )


def confirm_selected_workbook(
    engine: Engine,
    *,
    company_id: int,
    year_id: int,
    content: bytes,
    expected_sha256: str,
    actor: str,
    request_key: str,
    store: SourceStore,
    filename: str | None = None,
) -> dict[str, Any]:
    """Bind selected bytes to preview hash; accepted service still replans under lock."""
    actual = sha256(content).hexdigest()
    if not compare_digest(actual, expected_sha256):
        raise WorkbookImportError("selected file changed since preview; preview again")
    return confirm_workbook(
        engine,
        company_id=company_id,
        year_id=year_id,
        content=content,
        actor=actor,
        request_key=request_key,
        store=store,
        filename=filename,
    )


class WorkbookExportLimit(ValueError):
    pass


def export_workbook(
    engine: Engine,
    *,
    company_id: int,
    year_id: int,
    kind: str = "current",
    include_ledger: bool = False,
) -> bytes:
    """Export a scoped valid wire file; full raw ledger requires explicit replace."""
    from uuid import uuid4

    from sqlalchemy import func, select

    from aram_backend.domain.formula_bindings import store_binding
    from aram_backend.domain.workspace_plan import _encode, _object
    from aram_backend.models import LedgerBalance, WorkspaceHead
    from aram_backend.services.workspace_identity import canonical, reconstruct
    from aram_backend.services.workspace_workbook import (
        MAX_BYTES,
        MAX_ROWS,
        VERSION,
        write_workbook,
    )

    if kind not in {"blank", "synthetic", "current"} or (include_ledger and kind != "current"):
        raise ValueError("unsupported workbook export choice")
    with engine.connect() as connection, connection.begin():
        lock_capture(connection)
        with Session(bind=connection) as session:
            head = session.get(WorkspaceHead, year_id)
            if head is None:
                raise ValueError("explicit draft capture required")
            receipt = reconstruct(session, year_id, head.revision)
            snapshot = read_import_snapshot(
                session,
                company_id=company_id,
                year_id=year_id,
                revision=head.revision,
                digest=receipt["digest"],
            )
            period = dict(
                contract_version=VERSION,
                export_kind=kind,
                company_id=str(company_id),
                year_id=str(year_id),
                fiscal_year=str(snapshot.fiscal_year),
                base_revision=str(head.revision),
                base_digest=receipt["digest"],
                source_fingerprint=snapshot.source_fingerprint,
                file_id=str(uuid4()),
                ledger_mode="replace" if include_ledger or kind == "synthetic" else "keep",
                numbering_policy="preserve",
            )
            data: dict[str, list[dict[str, str]]] = {
                name: [] for name in ("Ledger", "Notes", "Mappings", "FormulaRows")
            }
            if kind == "synthetic":
                if snapshot.notes or snapshot.rows or snapshot.mappings or snapshot.accounts:
                    raise ValueError("synthetic sample requires an isolated empty captured period")
                data["Ledger"] = [
                    dict(
                        account_code="DEMO0001",
                        general_code="DEMO",
                        subsidiary_code="0001",
                        account_name="نمونه مصنوعی؛ مدرک مالی نیست",
                        fiscal_year=str(snapshot.fiscal_year),
                        opening="0",
                        debit="1",
                        credit="0",
                        closing="1",
                    )
                ]
                data["Notes"] = [
                    dict(
                        op="add",
                        note_id="temp:sample-note",
                        position="0",
                        note_number="1",
                        note_title="یادداشت مصنوعی آزمایشی",
                        statement="BS",
                        section="Synthetic",
                    )
                ]
                data["FormulaRows"] = [
                    dict(
                        op="add",
                        row_id="temp:sample-row",
                        note_id="temp:sample-note",
                        row_order="0",
                        label="مبلغ مصنوعی",
                        formula_logic='acct("DEMO0001")',
                    )
                ]
                data["Mappings"] = [
                    dict(
                        op="add",
                        mapping_id="temp:sample-map",
                        note_id="temp:sample-note",
                        account_code="DEMO0001",
                        mapping_type="closing",
                    )
                ]
            elif kind == "current":
                notes = {note.id: note for note in snapshot.notes}

                def owner(identity: str) -> dict[str, str]:
                    note = notes[identity]
                    return dict(
                        note_id=note.parent or note.id, subnote_id=note.id if note.parent else ""
                    )

                for note in snapshot.notes:
                    root = notes[note.parent] if note.parent else note
                    patch = _object(note.configuration)
                    patch.pop("statement", None)
                    patch.pop("section", None)
                    data["Notes"].append(
                        dict(
                            op="keep",
                            expected_revision=str(head.revision),
                            **owner(note.id),
                            position=str(note.position),
                            note_number=root.number,
                            note_title=root.title,
                            subnote_number=note.number if note.parent else "",
                            subnote_title=note.title if note.parent else "",
                            statement=note.statement,
                            section=note.section,
                            configuration_patch_json=_encode(patch),
                        )
                    )
                for row in snapshot.rows:
                    data["FormulaRows"].append(
                        dict(
                            op="keep",
                            row_id=row.id,
                            expected_revision=str(head.revision),
                            **owner(row.note),
                            row_order=str(row.order),
                            label=row.label,
                            formula_logic=row.expression or "",
                            bindings_json=canonical(store_binding(row.binding))
                            if row.binding
                            else "",
                        )
                    )
                for mapping in snapshot.mappings:
                    data["Mappings"].append(
                        dict(
                            op="keep",
                            mapping_id=mapping.id,
                            expected_revision=str(head.revision),
                            **owner(mapping.note),
                            account_code=mapping.account,
                            mapping_type=mapping.kind,
                        )
                    )
                if include_ledger:
                    payload = receipt["document"].get("workbook", {})
                    if payload.get("ledger") is not None:
                        for row in payload["ledger"]:
                            data["Ledger"].append(_raw_ledger_wire(row, snapshot.fiscal_year))
                    else:
                        version = session.scalar(
                            select(func.max(LedgerBalance.import_version)).where(
                                LedgerBalance.year_id == year_id
                            )
                        )
                        query = (
                            select(LedgerBalance)
                            .where(
                                LedgerBalance.year_id == year_id,
                                LedgerBalance.import_version == version,
                            )
                            .order_by(LedgerBalance.id)
                        )
                        for balance in session.scalars(query):
                            data["Ledger"].append(
                                _raw_ledger_wire(
                                    dict(
                                        account_code=balance.subsidiary_code,
                                        account_full_code=balance.account_full_code,
                                        general_code=balance.general_code,
                                        account_name=balance.account_name,
                                        entry_type=balance.entry_type,
                                        t1_code=balance.detail1_code,
                                        t2_code=balance.detail2_code,
                                        t3_code=balance.detail3_code,
                                        t4_code=balance.detail4_code,
                                        opening=balance.opening,
                                        debit=balance.debit,
                                        credit=balance.credit,
                                        closing=balance.closing,
                                        statement_balance=balance.statement_balance,
                                        source_note=balance.source_note,
                                        source_detail_note=balance.source_detail_note,
                                    ),
                                    snapshot.fiscal_year,
                                )
                            )
                            if len(data["Ledger"]) > MAX_ROWS:
                                raise WorkbookExportLimit(
                                    "ledger exceeds workbook protocol row limit"
                                )
                    if not data["Ledger"]:
                        raise ValueError("no raw ledger to replace; export structure with keep")
            if any(len(rows) > MAX_ROWS for rows in data.values()):
                raise WorkbookExportLimit("workbook protocol row limit exceeded")
            content = write_workbook(period, {name: tuple(rows) for name, rows in data.items()})
            if len(content) > MAX_BYTES:
                raise WorkbookExportLimit("workbook protocol byte limit exceeded")
            result = read_workbook(content)
            if result.errors:
                raise ValueError("exported workbook does not fit the wire contract")
            return content


def _raw_ledger_wire(row: dict[str, Any], fiscal_year: int) -> dict[str, str]:
    def text(key: str) -> str:
        return "" if row.get(key) is None else str(row[key])

    result = {
        field: text(field)
        for field in (
            "account_name",
            "entry_type",
            "opening",
            "debit",
            "credit",
            "closing",
            "statement_balance",
            "source_note",
            "source_detail_note",
        )
    }
    result.update(
        account_code=text("account_full_code")
        if "account_full_code" in row
        else text("general_code") + text("account_code"),
        general_code=text("general_code"),
        subsidiary_code=text("account_code"),
        fiscal_year=str(fiscal_year),
    )
    result.update({f"detail{i}_code": text(f"t{i}_code") for i in range(1, 5)})
    return result


def _changes(before: Any, after: Any) -> list[dict[str, Any]]:
    old = {item.id: json.loads(json.dumps(asdict(item), default=str)) for item in before}
    new = {item.id: json.loads(json.dumps(asdict(item), default=str)) for item in after}
    return [
        dict(
            id=identity,
            operation="add"
            if identity not in old
            else "delete"
            if identity not in new
            else "update",
            before=old.get(identity),
            after=new.get(identity),
        )
        for identity in sorted(old.keys() | new.keys())
        if old.get(identity) != new.get(identity)
    ]


def _preview_key(root: str) -> bytes:
    """Persistent server-only signing key, atomically installed; no source/DB writes.

    Link publishes a complete0600 inode, so parallel first previews never read a
    partial key. Never regenerate an existing malformed key or leak its path.
    """
    directory = Path(root)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / ".workbook-preview.key"
    if not target.exists():
        fd, temporary = tempfile.mkstemp(prefix=".preview-key-", dir=directory)
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(secrets.token_bytes(32))
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary, target)
            except FileExistsError:
                pass
        finally:
            os.unlink(temporary)
    key = target.read_bytes()
    if len(key) != 32:
        raise OSError("invalid preview signing key")
    return key


def preview_authorization(root: str, *, actor: str, company: int, year: int, content: bytes) -> str:
    """Deterministic server authorization bound to exact Period revision+file.

    File hash covers embedded base revision/digest/source fingerprint. No expiry:
    locked freshness rejects first imports against stale versions; immutable
    receipt replay must remain possible after process restart or newer heads.
    """
    payload = json.dumps(
        ["workbook-preview-v1", actor, company, year, sha256(content).hexdigest()],
        separators=(",", ":"),
    )
    return hmac.new(_preview_key(root), payload.encode(), sha256).hexdigest()
