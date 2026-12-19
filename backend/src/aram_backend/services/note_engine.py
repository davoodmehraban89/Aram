"""Note engine (Phase 3, ADR-020): evaluate disclosure-row formulas safely.

Computes note row values on demand from the latest ledger import using the safe
formula grammar (no eval). Rows may reference earlier rows and other notes; cross
note references are cycle-detected. Each row reports the accounts it references
for drill-down.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.formula import (
    Binary,
    Call,
    FormulaError,
    Str,
    Unary,
    eval_formula,
    parse_formula,
)
from aram_backend.domain.formula_bindings import (
    BindingError,
    CallBinding,
    evaluate_bound,
    load_binding,
)
from aram_backend.models import LedgerBalance, NoteDefinition

_ZERO = Decimal(0)
_FIELDS = {"opening", "debit", "credit", "closing"}


class NoteEngineError(ValueError):
    """Raised when a note cannot be evaluated."""


def _balances(session: Session, year_id: int) -> dict[str, LedgerBalance]:
    version = session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )
    if version is None:
        return {}
    rows = session.scalars(
        select(LedgerBalance).where(
            LedgerBalance.year_id == year_id, LedgerBalance.import_version == version
        )
    ).all()
    return {b.account_full_code: b for b in rows}


def _referenced_accounts(node: object) -> set[str]:
    found: set[str] = set()
    if isinstance(node, Call):
        if node.name == "acct" and node.args and isinstance(node.args[0], Str):
            found.add(node.args[0].value)
        for arg in node.args:
            found |= _referenced_accounts(arg)
    elif isinstance(node, Binary):
        found |= _referenced_accounts(node.left) | _referenced_accounts(node.right)
    elif isinstance(node, Unary):
        found |= _referenced_accounts(node.operand)
    return found


def evaluate_note(
    session: Session,
    note_id: int,
    *,
    workspace_revision: int | None = None,
    workspace_year_id: int | None = None,
    _workspace: dict[str, Any] | None = None,
    _stack: tuple[int, ...] = (),
    _cache: dict[int, dict[str, object]] | None = None,
) -> dict[str, object]:
    if workspace_revision is not None:
        if _workspace is not None or _stack or _cache is not None:
            raise NoteEngineError("revision context must be created at the root")
        if workspace_year_id is None:
            original = session.get(NoteDefinition, note_id)
            if original is None:
                raise NoteEngineError("historical root requires workspace_year_id")
            workspace_year_id = original.year_id
        _workspace = _revision_context(session, workspace_year_id, workspace_revision)
    elif workspace_year_id is not None:
        raise NoteEngineError("workspace_year_id requires an explicit revision")
    if _cache is not None and note_id in _cache:
        return _cache[note_id]
    if note_id in _stack:
        raise NoteEngineError(f"circular note reference involving note {note_id}")
    note = (
        _workspace["notes"].get(note_id)
        if _workspace is not None
        else session.get(NoteDefinition, note_id)
    )
    if note is None:
        raise NoteEngineError(f"note {note_id} does not exist")

    balances = (
        _workspace["balances"] if _workspace is not None else _balances(session, note.year_id)
    )
    rows = sorted(note.rows, key=lambda r: r.row_order)
    values: dict[int, Decimal] = {}
    stable_values: dict[str, Decimal] = {}
    stack = _stack + (note_id,)
    cache: dict[int, dict[str, object]] = _cache if _cache is not None else {}

    def _other_note_row(note_number: str, row_order: int) -> Decimal:
        other = session.scalar(
            select(NoteDefinition)
            .where(
                NoteDefinition.year_id == note.year_id, NoteDefinition.note_number == note_number
            )
            .order_by(NoteDefinition.version.desc())
            .limit(1)
        )
        if other is None:
            raise FormulaError(f"note '{note_number}' not found")
        result = evaluate_note(session, other.id, _stack=stack, _cache=cache)
        for row in cast(list[dict[str, object]], result["rows"]):
            if row["row_order"] == row_order:
                return Decimal(str(row["value"]))
        raise FormulaError(f"note '{note_number}' has no row {row_order}")

    def resolver(name: str, args: tuple[Any, ...]) -> Decimal:
        if name == "acct":
            if not args or not isinstance(args[0], str):
                raise FormulaError("acct() requires an account code string")
            field = args[1] if len(args) > 1 else "closing"
            if field not in _FIELDS:
                raise FormulaError(f"unknown account field '{field}'")
            balance = balances.get(args[0])
            if balance is None:
                raise FormulaError(f"account '{args[0]}' not found in the latest import")
            return cast(Decimal, getattr(balance, field))
        if name == "row":
            if not args:
                raise FormulaError("row() requires a row order")
            order = int(args[0])
            if order not in values:
                raise FormulaError(f"row {order} is not an earlier computed row")
            return values[order]
        if name == "note":
            if len(args) < 2 or not isinstance(args[0], str):
                raise FormulaError("note() requires a note number and row order")
            return _other_note_row(args[0], int(args[1]))
        if name == "sum":
            return sum((Decimal(a) for a in args), _ZERO)
        if name == "abs":
            if len(args) != 1:
                raise FormulaError("abs() requires one argument")
            return abs(Decimal(args[0]))
        raise FormulaError(f"unknown function '{name}'")

    def stable_reference(binding: CallBinding) -> Decimal:
        if _workspace is None:
            raise FormulaError("missing workspace context")
        target = binding.target
        if _workspace["owners"].get(target.row) != target.note:
            raise FormulaError("stable target ownership mismatch")
        target_id = _workspace["note_ids"].get(target.note)
        if target_id is None:
            raise FormulaError("stable target is outside this year")
        if binding.call.name == "row":
            if target_id != note_id or target.row not in stable_values:
                raise FormulaError("stable local row is not earlier")
            return stable_values[target.row]
        result = evaluate_note(
            session, target_id, _workspace=_workspace, _stack=stack, _cache=cache
        )
        for item in cast(list[dict[str, object]], result["rows"]):
            if item["row_identity"] == target.row:
                return Decimal(str(item["value"]))
        raise FormulaError("stable target row not found")

    out_rows = []
    for row in rows:
        # Retained contexts supply namespace rows with stable UUIDs.
        row_identity = (
            cast(str, cast(SimpleNamespace, row).identity) if _workspace is not None else None
        )
        referenced: set[str] = set()
        if row.formula_logic:
            try:
                ast = parse_formula(row.formula_logic)
                referenced = _referenced_accounts(ast)
                if _workspace is None:
                    value = eval_formula(row.formula_logic, resolver)
                else:
                    stored = _workspace["bindings"].get(row_identity)
                    if stored is None:
                        raise FormulaError("missing persisted row binding; reconcile diagnostic")
                    bound = load_binding(stored)
                    if bound.expression != row.formula_logic:
                        raise FormulaError("stale persisted row binding")
                    value = evaluate_bound(bound, stable_reference, resolver)
            except (FormulaError, BindingError) as exc:
                raise NoteEngineError(
                    f"note {note.note_number} row {row.row_order}: {exc}"
                ) from exc
        else:
            value = _ZERO
        values[row.row_order] = value
        if row_identity is not None:
            stable_values[row_identity] = value
        out_rows.append(
            {
                "row_order": row.row_order,
                "label": row.label,
                "formula": row.formula_logic,
                "value": str(value),
                "accounts_referenced": sorted(referenced),
                **({"row_identity": row_identity} if _workspace is not None else {}),
            }
        )

    result = {
        "note_id": note.id,
        "note_number": note.note_number,
        "title": note.title,
        "rows": out_rows,
    }
    cache[note_id] = result
    return result


def evaluate_year_notes(session: Session, year_id: int) -> list[dict[str, object]]:
    notes = session.scalars(
        select(NoteDefinition)
        .where(NoteDefinition.year_id == year_id)
        .order_by(NoteDefinition.note_number)
    ).all()
    cache: dict[int, dict[str, object]] = {}
    return [evaluate_note(session, note.id, _cache=cache) for note in notes]


__all__ = ["evaluate_note", "evaluate_year_notes", "NoteEngineError"]


def _revision_context(session: Session, year_id: int, revision: int) -> dict[str, Any]:
    """Explicit draft preview through the real evaluator, never implicit activation."""
    from aram_backend.services.workspace_identity import reconstruct

    document = reconstruct(session, year_id, revision)["document"]
    if "workbook" in document:
        from aram_backend.services.workspace_import import workbook_context

        return workbook_context(document["workbook"], year_id)
    identities = document["identities"]
    notes: dict[Any, Any] = {}
    owners: dict[str, str] = {}
    note_ids: dict[str, Any] = {}
    for source in document["source"]["notes"]:
        uuid = identities[source["identity"]]
        note_ids[uuid] = source["legacy_id"]
        rows = []
        for row in source["rows"]:
            row_uuid = identities[row["identity"]]
            owners[row_uuid] = uuid
            rows.append(
                SimpleNamespace(
                    identity=row_uuid,
                    row_order=row["order"],
                    label=row["label"],
                    formula_logic=row["expression"],
                )
            )
        notes[source["legacy_id"]] = SimpleNamespace(
            id=source["legacy_id"],
            year_id=year_id,
            note_number=source["number"],
            title=source["title"],
            rows=rows,
        )
    if "editor_graph" in document:
        from aram_backend.domain.workspace_plan import load_graph

        graph = load_graph(document["editor_graph"])
        source_rows = {
            identities[row["identity"]]: row
            for source in document["source"]["notes"]
            for row in source["rows"]
        }
        legacy_ids = {
            identities[source["identity"]]: source["legacy_id"]
            for source in document["source"]["notes"]
        }
        notes, owners, note_ids = {}, {}, {}
        for node in graph.notes:
            root_id = legacy_ids.get(node.id, node.id)
            note_ids[node.id] = root_id
            editor_rows = []
            for uuid in node.rows:
                row = source_rows[uuid]
                owners[uuid] = node.id
                editor_rows.append(
                    SimpleNamespace(
                        identity=uuid,
                        row_order=row["order"],
                        label=row["label"],
                        formula_logic=row["expression"],
                    )
                )
            notes[root_id] = SimpleNamespace(
                id=root_id,
                year_id=year_id,
                note_number=node.number,
                title=node.title,
                rows=editor_rows,
            )
    balances = {
        code: SimpleNamespace(**{field: Decimal(value) for field, value in fields})
        for code, fields in document["source"]["balances"]
    }
    return {
        "notes": notes,
        "owners": owners,
        "note_ids": note_ids,
        "balances": balances,
        "bindings": document["bindings"],
    }


def evaluate_workspace_note(
    session: Session, year_id: int, revision: int, note_uuid: str
) -> dict[str, object]:
    """Explicit UUID root, including inserted notes without a legacy integer ID."""
    context = _revision_context(session, year_id, revision)
    root = context["note_ids"].get(note_uuid)
    if root is None:
        raise NoteEngineError("note identity is outside this retained revision")
    return evaluate_note(session, root, _workspace=context)
