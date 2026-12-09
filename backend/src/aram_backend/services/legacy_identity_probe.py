"""Read-only legacy identity/binding probe; no DB migration or cutover.

Every legacy definition/row ID is retained separately, including simultaneously
referenced revisions. Printable-number groups are never collapsed by this probe.
Requires a quiescent input database; separate reads are not a transaction/epoch
attestation against concurrent legacy writers. No cutover uses this probe.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from aram_backend.domain.formula import FormulaError
from aram_backend.domain.formula_bindings import (
    Address,
    BindingError,
    BoundFormula,
    CallBinding,
    Target,
    bind_formula,
    evaluate_bound,
)
from aram_backend.models import FiscalYear, NoteDefinition
from aram_backend.services.note_engine import _balances


@dataclass(frozen=True)
class LegacyRow:
    identity: str
    note: str
    order: int
    label: str
    expression: str | None
    sorting_rule: str | None


@dataclass(frozen=True)
class LegacyNote:
    identity: str
    legacy_id: int
    number: str
    version: int
    title: str
    configuration: str
    rows: tuple[LegacyRow, ...]


@dataclass(frozen=True)
class LegacySnapshot:
    year_id: int
    notes: tuple[LegacyNote, ...]
    balances: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]


def read_legacy_snapshot(session: Session, year_id: int) -> LegacySnapshot:
    if session.new or session.dirty or session.deleted:
        raise BindingError("probe requires a clean read-only session")
    if session.get(FiscalYear, year_id) is None:
        raise BindingError("fiscal year not found")
    notes = session.scalars(
        select(NoteDefinition)
        .where(NoteDefinition.year_id == year_id)
        .options(selectinload(NoteDefinition.rows))
        .order_by(NoteDefinition.id)
    ).all()
    return LegacySnapshot(
        year_id,
        tuple(
            LegacyNote(
                identity=f"legacy-note:{note.id}",
                legacy_id=note.id,
                number=note.note_number,
                version=note.version,
                title=note.title,
                configuration=json.dumps(
                    note.configuration_json, ensure_ascii=False, sort_keys=True, allow_nan=False
                ),
                rows=tuple(
                    LegacyRow(
                        f"legacy-row:{row.id}",
                        f"legacy-note:{note.id}",
                        row.row_order,
                        row.label,
                        row.formula_logic,
                        row.sorting_rule_id,
                    )
                    for row in sorted(note.rows, key=lambda r: r.row_order)
                ),
            )
            for note in notes
        ),
        tuple(
            (
                code,
                tuple(
                    (field, str(getattr(balance, field)))
                    for field in ("opening", "debit", "credit", "closing")
                ),
            )
            for code, balance in sorted(_balances(session, year_id).items())
        ),
    )


def bind_legacy_snapshot(
    snapshot: LegacySnapshot,
    *,
    previous: dict[str, BoundFormula] | None = None,
    diagnostics: list[dict[str, Any]] | None = None,
) -> dict[str, BoundFormula]:
    notes = {note.identity: note for note in snapshot.notes}
    all_rows = {row.identity: row for note in snapshot.notes for row in note.rows}
    output = {}
    for note in snapshot.notes:
        for row in note.rows:
            if not row.expression:
                continue

            def resolve(
                address: Address, source_note: LegacyNote = note, source_row: LegacyRow = row
            ) -> Target:
                if address.kind == "subnote":
                    raise BindingError(
                        "legacy hierarchy is unknown; explicit reconciliation required"
                    )
                if address.kind == "local":
                    target_note = source_note
                else:
                    candidates = [n for n in snapshot.notes if n.number == address.root]
                    if not candidates:
                        raise BindingError("legacy root reference not found")
                    latest = max(n.version for n in candidates)
                    effective = [n for n in candidates if n.version == latest]
                    if len(effective) != 1:
                        raise BindingError("ambiguous legacy resolver target")
                    target_note = effective[0]
                rows = [r for r in target_note.rows if r.order == address.order]
                if len(rows) != 1:
                    raise BindingError("missing/ambiguous legacy row")
                if address.kind == "local" and rows[0].order >= source_row.order:
                    raise BindingError("local dependency must precede the source row")
                return Target(target_note.identity, rows[0].identity)

            def validate(target: Target) -> None:
                if (
                    target.note not in notes
                    or target.row not in all_rows
                    or all_rows[target.row].note != target.note
                ):
                    raise BindingError("target is outside this year or row ownership differs")

            try:
                output[row.identity] = bind_formula(
                    row.expression,
                    resolve,
                    validate,
                    previous=(previous or {}).get(row.identity),
                )
            except (BindingError, FormulaError) as exc:
                if diagnostics is None:
                    raise
                diagnostics.append(
                    {
                        "code": "BINDING_ERROR",
                        "note_id": note.identity,
                        "legacy_note_id": note.legacy_id,
                        "row_id": row.identity,
                        "row_order": row.order,
                        "column": "formula_logic",
                        "expression": row.expression,
                        "reason": str(exc),
                        "message_fa": "مقصد فرمول روشن نیست؛ فقط همین ردیف نیازمند تعیین تکلیف است.",
                    }
                )
    return output


def evaluate_legacy_snapshot(
    snapshot: LegacySnapshot, bindings: dict[str, BoundFormula]
) -> dict[str, str]:
    """Evaluate a bound snapshot without rereading mutable labels/order from DB.

    Retains the legacy engine's note-level recursion and earlier-local-row policy;
    does not certify a persisted migration or replace the production evaluator.
    """
    notes = {note.identity: note for note in snapshot.notes}
    balances = {code: dict(fields) for code, fields in snapshot.balances}
    cache: dict[str, dict[str, Decimal]] = {}

    def note_values(identity: str, stack: tuple[str, ...]) -> dict[str, Decimal]:
        if identity in stack:
            raise BindingError("circular note reference")
        if identity in cache:
            return cache[identity]
        if identity not in notes:
            raise BindingError("missing note identity")
        values: dict[str, Decimal] = {}
        for row in sorted(notes[identity].rows, key=lambda r: r.order):
            if row.expression is None or not row.expression:
                values[row.identity] = Decimal(0)
                continue
            bound = bindings.get(row.identity)
            if bound is None or bound.expression != row.expression:
                raise BindingError("missing or stale stored row binding")

            def reference(binding: CallBinding) -> Decimal:
                target = binding.target
                if binding.call.name == "row":
                    if target.note != identity or target.row not in values:
                        raise BindingError("local stable row is not an earlier computed row")
                    return values[target.row]
                target_values = note_values(target.note, (*stack, identity))
                if target.row not in target_values:
                    raise BindingError("missing stable target row")
                return target_values[target.row]

            def ordinary(name: str, args: tuple[object, ...]) -> Decimal:
                if name == "acct":
                    if not args or not isinstance(args[0], str):
                        raise BindingError("account code string required")
                    field = args[1] if len(args) > 1 else "closing"
                    if (
                        field not in {"opening", "debit", "credit", "closing"}
                        or args[0] not in balances
                    ):
                        raise BindingError("missing account or invalid field")
                    return Decimal(balances[args[0]][str(field)])
                if name == "sum":
                    return sum((Decimal(str(arg)) for arg in args), Decimal(0))
                if name == "abs" and len(args) == 1:
                    return abs(Decimal(str(args[0])))
                raise BindingError("unknown function/signature")

            values[row.identity] = evaluate_bound(bound, reference, ordinary)
        cache[identity] = values
        return values

    return {
        row: str(value)
        for note in snapshot.notes
        for row, value in note_values(note.identity, ()).items()
    }
