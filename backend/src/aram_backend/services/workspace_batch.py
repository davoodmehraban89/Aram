"""Pure, scoped workbook graph proposal. No database writes or apply authority."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from functools import partial

from aram_backend.domain.formula import Binary, Call, Str, Unary, parse_formula
from aram_backend.domain.formula_bindings import Address, BoundFormula, Target, bind_formula
from aram_backend.domain.workspace_plan import Note, _encode, _object
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.services.note_engine import _FIELDS as ACCOUNT_FIELDS
from aram_backend.services.workspace_ledger import validate_ledger
from aram_backend.services.workspace_workbook import CellError, read_workbook


@dataclass(frozen=True)
class FormulaRow:
    id: str
    note: str
    order: int
    label: str
    expression: str | None
    binding: BoundFormula | None = None
    sorting_rule_id: str | None = None


@dataclass(frozen=True)
class AccountMapping:
    id: str
    note: str
    account: str
    kind: str


@dataclass(frozen=True)
class Snapshot:
    company_id: int
    year_id: int
    fiscal_year: int
    revision: int
    digest: str
    source_fingerprint: str
    notes: tuple[Note, ...] = ()
    rows: tuple[FormulaRow, ...] = ()
    mappings: tuple[AccountMapping, ...] = ()
    accounts: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Proposal:
    notes: tuple[Note, ...]
    rows: tuple[FormulaRow, ...]
    mappings: tuple[AccountMapping, ...]
    ledger_mode: str
    ledger: tuple[LedgerRecord, ...]


@dataclass(frozen=True)
class BatchValidation:
    proposal: Proposal | None = None
    errors: tuple[CellError, ...] = ()


def propose_workbook(content: bytes, snapshot: Snapshot) -> BatchValidation:
    """Caller owns snapshot authentication/freshness; confirmation must replan.

    Temporary IDs are proposal-local, not persisted UUIDs. A later transaction
    must reserve them once together with the immutable replay receipt.
    """
    try:
        ledger = validate_ledger(
            content,
            company_id=snapshot.company_id,
            year_id=snapshot.year_id,
            fiscal_year=snapshot.fiscal_year,
        )
    except RecursionError:
        return BatchValidation(
            errors=(
                CellError("Period", 0, "", "nested_input", "ساختار فایل بیش از حد تو در تو است"),
            )
        )
    if ledger.errors:
        return BatchValidation(errors=ledger.errors)
    wire = read_workbook(content)
    period = wire.rows("Period")[0]
    errors: list[CellError] = []
    origins: dict[str, tuple[str, int]] = {}
    for ledger_record in ledger.records:
        for column in ("opening", "debit", "credit", "closing", "statement_balance"):
            amount = getattr(ledger_record, column)
            if amount is not None and not -(2**63) <= amount <= 2**63 - 1:
                errors.append(
                    CellError(
                        "Ledger",
                        ledger_record.row_number,
                        column,
                        "money_range",
                        "مبلغ خارج از محدوده ذخیره عدد صحیح ۶۴ بیتی است",
                    )
                )

    def error(sheet: str, row: int, column: str, code: str, message: str) -> None:
        errors.append(CellError(sheet, row, column, code, message))

    for column, expected in (
        ("base_revision", str(snapshot.revision)),
        ("base_digest", snapshot.digest),
        ("source_fingerprint", snapshot.source_fingerprint),
    ):
        if period[column] != expected:
            error(
                "Period",
                dict(wire.locations)["Period"][0],
                column,
                "stale",
                "نسخه یا منبع فایل تغییر کرده است؛ خروجی تازه بگیرید",
            )
    if period["numbering_policy"] != "preserve":
        error(
            "Period",
            2,
            "numbering_policy",
            "unsupported_policy",
            "شماره‌گذاری مجدد به تصمیم صریح جداگانه نیاز دارد",
        )
    notes = {n.id: n for n in snapshot.notes}
    rows = {r.id: r for r in snapshot.rows}
    mappings = {m.id: m for m in snapshot.mappings}
    original_rows = dict(rows)
    owner_contexts: list[tuple[str, str, str]] = []
    root_contexts: list[tuple[str, str, dict[str, str]]] = []
    base_notes = dict(notes)
    registry = {n.id: "Notes" for n in snapshot.notes}
    for sheet, identities in (("FormulaRows", rows), ("Mappings", mappings)):
        for identity in identities:
            if identity in registry:
                raise ValueError("trusted snapshot has duplicate identities")
            registry[identity] = sheet
    if (
        len(notes) != len(snapshot.notes)
        or len(rows) != len(snapshot.rows)
        or len(mappings) != len(snapshot.mappings)
    ):
        raise ValueError("trusted snapshot has duplicate identities")
    if any(identity.startswith("temp:") for identity in registry):
        raise ValueError("trusted retained snapshot cannot use temporary identities")
    if errors:
        return BatchValidation(errors=tuple(errors))

    def target(record: dict[str, str]) -> str:
        return record["subnote_id"] or record["note_id"]

    for sheet, store in (("Notes", notes), ("FormulaRows", rows), ("Mappings", mappings)):
        for line, record in zip(dict(wire.locations)[sheet], wire.rows(sheet), strict=True):
            identity = (
                target(record)
                if sheet == "Notes"
                else record["row_id" if sheet == "FormulaRows" else "mapping_id"]
            )
            origins[identity] = (sheet, line)
            op = record["op"]
            if op == "add":
                if identity in registry:
                    error(sheet, line, "op", "identity", "شناسه افزودنی قبلاً وجود دارد")
                    continue
                registry[identity] = sheet
            elif registry.get(identity) != sheet or identity not in store:
                error(sheet, line, "op", "identity_kind", "شناسه در این دوره و نوع وجود ندارد")
                continue
            elif record["expected_revision"] != str(snapshot.revision):
                error(
                    sheet,
                    line,
                    "expected_revision",
                    "revision",
                    "نسخه ردیف با نسخه مبنا یکسان نیست",
                )
                continue
            if sheet == "Notes" and op in {"delete", "keep"}:
                declared_parent = record["note_id"] if record["subnote_id"] else None
                if base_notes[identity].parent != declared_parent:
                    error(
                        sheet,
                        line,
                        "note_id",
                        "base_parent",
                        "والد اعلام‌شده با والد زیریادداشت در نسخه مبنا یکسان نیست",
                    )
                    continue
            if sheet == "Notes" and op != "delete" and record["subnote_id"]:
                root_contexts.append((identity, record["note_id"], record))
            if sheet in {"FormulaRows", "Mappings"} and op != "delete":
                owner_contexts.append((identity, record["note_id"], record["subnote_id"]))
            if op == "delete":
                del store[identity]
                continue
            try:
                if sheet == "Notes":
                    parent = record["note_id"] if record["subnote_id"] else None
                    old = notes.get(identity)
                    if old is not None and op == "keep":
                        continue
                    if old is not None and op == "update" and parent != old.parent:
                        raise ValueError("parent requires move")
                    prefix = "subnote" if parent else "note"
                    position = (
                        int(record["position"])
                        if record["position"]
                        else old.position
                        if old
                        else 0
                    )
                    configuration = _object(old.configuration) if old else {}
                    patch = _object(record["configuration_patch_json"] or "{}")
                    if {"statement", "section"} & patch.keys():
                        raise ValueError("typed metadata required")
                    configuration.update(patch)
                    notes[identity] = Note(
                        identity,
                        parent,
                        position,
                        record[prefix + "_number"] or (old.number if old else ""),
                        record[prefix + "_title"] or (old.title if old else ""),
                        record["statement"] or (old.statement if old else ""),
                        record["section"] or (old.section if old else ""),
                        _encode(configuration),
                    )
                elif sheet == "FormulaRows":
                    old_row = rows.get(identity)
                    if op == "keep":
                        continue
                    owner = target(record)
                    if old_row and op == "update" and owner != old_row.note:
                        raise ValueError("owner requires move")
                    rows[identity] = FormulaRow(
                        identity,
                        owner,
                        int(record["row_order"]),
                        record["label"],
                        record["formula_logic"],
                        sorting_rule_id=old_row.sorting_rule_id if old_row else None,
                    )
                else:
                    if op == "keep":
                        continue
                    mappings[identity] = AccountMapping(
                        identity, target(record), record["account_code"], record["mapping_type"]
                    )
            except (ValueError, RecursionError, TypeError):
                error(
                    sheet, line, "op", "operation_fields", "فیلدهای عملیات یا تنظیمات معتبر نیستند"
                )

    def node_error(identity: str, column: str, code: str, message: str) -> None:
        sheet, line = origins.get(identity, (registry.get(identity, "Period"), 0))
        error(sheet, line, column, code, message)

    for identity, root_id, child_id in owner_contexts:
        root = notes.get(root_id)
        child = notes.get(child_id) if child_id else None
        if (
            root is None
            or root.parent is not None
            or (child_id and (child is None or child.parent != root_id))
        ):
            node_error(
                identity,
                "subnote_id" if child_id else "note_id",
                "parent_context",
                "ریشه باید یادداشت اصلی باشد و زیریادداشت باید متعلق به همان ریشه باشد",
            )
    for identity, root_id, record in root_contexts:
        root = notes.get(root_id)
        if root is None or root.parent is not None:
            node_error(identity, "note_id", "root_context", "ریشه اعلام‌شده یادداشت اصلی معتبر نیست")
            continue
        for column, expected in (
            ("note_number", root.number),
            ("note_title", root.title),
            ("statement", root.statement),
            ("section", root.section),
        ):
            if record[column] and record[column] != expected:
                node_error(
                    identity,
                    column,
                    "root_context",
                    "اطلاعات ریشه در ردیف زیریادداشت با یادداشت اصلی مقصد متناقض است",
                )
    addresses: set[tuple[str | None, str]] = set()
    positions: set[tuple[str | None, int]] = set()
    for note in notes.values():
        parent_note = notes.get(note.parent) if note.parent else None
        if note.parent and (
            parent_note is None or parent_note.parent is not None or parent_note.id == note.id
        ):
            node_error(note.id, "note_id", "parent", "والد باید یادداشت ریشه همین دوره باشد")
        elif parent_note and (
            parent_note.statement != note.statement or parent_note.section != note.section
        ):
            node_error(
                note.id,
                "statement",
                "parent_metadata",
                "صورت و بخش زیریادداشت باید با والد یکسان باشد",
            )
        if (
            not note.number.strip()
            or len(note.number) > 32
            or not note.title.strip()
            or len(note.title) > 512
            or note.statement not in {"BS", "IS", "CF", "EQ"}
            or not note.section.strip()
            or note.position < 0
        ):
            node_error(
                note.id,
                "note_number",
                "note_metadata",
                "شماره، عنوان، صورت، بخش و جایگاه معتبر لازم است",
            )
        key = (note.parent, note.number)
        position_key = (note.parent, note.position)
        if key in addresses or position_key in positions:
            node_error(note.id, "position", "ambiguous_note", "شماره یا جایگاه هم‌سطح تکراری است")
        addresses.add(key)
        positions.add(position_key)
    row_positions: set[tuple[str, int]] = set()
    for row in rows.values():
        if (
            row.note not in notes
            or row.order < 0
            or len(row.label) > 512
            or (row.note, row.order) in row_positions
        ):
            node_error(row.id, "row_order", "row_owner", "مالک یا جایگاه ردیف معتبر و یکتا نیست")
        row_positions.add((row.note, row.order))
    accounts = (
        snapshot.accounts
        if ledger.ledger_mode == "keep"
        else frozenset(r["account_code"] for r in wire.rows("Ledger"))
    )
    mapping_keys: set[tuple[str, str]] = set()
    for mapping in mappings.values():
        if (
            mapping.note not in notes
            or mapping.account not in accounts
            or len(mapping.account) > 64
            or mapping.kind not in {"closing", "opening", "debit", "credit"}
        ):
            node_error(
                mapping.id, "account_code", "mapping_target", "حساب، نوع یا مقصد نگاشت معتبر نیست"
            )
        key_mapping = (mapping.account, mapping.kind)
        if key_mapping in mapping_keys:
            node_error(
                mapping.id, "account_code", "ambiguous_mapping", "نگاشت حساب و نوع تکراری است"
            )
        mapping_keys.add(key_mapping)
    if errors:
        return BatchValidation(errors=tuple(errors))

    def validate_target(value: Target) -> None:
        if value.row not in rows or rows[value.row].note != value.note or value.note not in notes:
            raise ValueError("binding target removed or foreign")

    def resolve(address: Address, owner: str) -> Target:
        if address.kind == "local":
            note_id = owner
        else:
            roots = [n for n in notes.values() if n.parent is None and n.number == address.root]
            if len(roots) != 1:
                raise ValueError("ambiguous root")
            note_id = roots[0].id
            if address.kind == "subnote":
                children = [
                    n for n in notes.values() if n.parent == note_id and n.number == address.child
                ]
                if len(children) != 1:
                    raise ValueError("ambiguous child")
                note_id = children[0].id
        candidates = [r for r in rows.values() if r.note == note_id and r.order == address.order]
        if len(candidates) != 1:
            raise ValueError("reference row missing")
        return Target(note_id, candidates[0].id)

    dependencies: dict[str, set[str]] = {}
    note_dependencies: dict[str, set[str]] = {identity: set() for identity in notes}
    cross_note_rows: dict[str, str] = {}
    for identity, row in tuple(rows.items()):
        previous = original_rows.get(identity)
        try:
            if not row.expression:
                rows[identity] = replace(row, binding=None)
                dependencies[identity] = set()
                continue
            _check_expression(row.expression, accounts)
            if (
                previous
                and previous.expression
                and (previous.binding is None or previous.binding.expression != previous.expression)
            ):
                raise ValueError("trusted previous binding missing or inconsistent")
            binding = bind_formula(
                row.expression,
                partial(resolve, owner=row.note),
                validate_target,
                previous=previous.binding if previous else None,
            )
            if any(
                call.call.name == "row"
                and (call.target.note != row.note or rows[call.target.row].order >= row.order)
                for call in binding.calls
            ):
                raise ValueError("local binding must remain an earlier row of the same note")
            for call in binding.calls:
                if call.call.name != "row":
                    note_dependencies[row.note].add(call.target.note)
                    cross_note_rows[identity] = row.note
            rows[identity] = replace(row, binding=binding)
            dependencies[identity] = {call.target.row for call in binding.calls}
        except (ValueError, RecursionError, TypeError):
            node_error(
                identity,
                "formula_logic",
                "formula_binding",
                "فرمول یا اتصال پایدار آن معتبر نیست؛ ارجاع را صریح اصلاح کنید",
            )
    for identity in _cyclic_nodes(dependencies):
        node_error(
            identity,
            "formula_logic",
            "formula_cycle",
            "چرخه یا وابستگی به چرخه در فرمول‌ها وجود دارد",
        )
    # evaluate_note evaluates the whole target note under a note-level stack,
    # even when the requested target row itself is a constant.
    cyclic_notes = _cyclic_nodes(note_dependencies)
    for identity, owner in cross_note_rows.items():
        if owner in cyclic_notes:
            node_error(
                identity,
                "formula_logic",
                "note_cycle",
                "فراخوانی کامل یادداشت‌ها به چرخه می‌رسد؛ حتی اگر ارجاع ردیف‌ها بدون چرخه باشد",
            )
    if errors:
        return BatchValidation(errors=tuple(errors))
    row_ids: dict[str, list[str]] = {}
    for row in sorted(rows.values(), key=lambda item: (item.order, item.id)):
        row_ids.setdefault(row.note, []).append(row.id)
    return BatchValidation(
        Proposal(
            tuple(replace(note, rows=tuple(row_ids.get(note.id, ()))) for note in notes.values()),
            tuple(rows.values()),
            tuple(mappings.values()),
            ledger.ledger_mode or "keep",
            ledger.records,
        )
    )


def _check_expression(expression: str, accounts: frozenset[str]) -> None:
    pending = [parse_formula(expression)]
    while pending:
        node = pending.pop()
        if isinstance(node, Binary):
            pending.extend((node.left, node.right))
        elif isinstance(node, Unary):
            pending.append(node.operand)
        elif isinstance(node, Str):
            raise ValueError("text is not an arithmetic operand")
        elif isinstance(node, Call):
            if node.name == "acct":
                if (
                    not 1 <= len(node.args) <= 2
                    or not isinstance(node.args[0], Str)
                    or node.args[0].value not in accounts
                ):
                    raise ValueError("account is outside selected source")
                if len(node.args) == 2 and (
                    not isinstance(node.args[1], Str) or node.args[1].value not in ACCOUNT_FIELDS
                ):
                    raise ValueError("account field is invalid")
            elif node.name in {"row", "note", "subnote"}:
                pass  # Exact static reference signatures validated by bind_formula.
            elif node.name in {"abs", "sum"}:
                if node.name == "abs" and len(node.args) != 1:
                    raise ValueError("abs requires one argument")
                pending.extend(node.args)
            else:
                raise ValueError("unknown function")


def _cyclic_nodes(dependencies: dict[str, set[str]]) -> set[str]:
    """Nodes in or depending on cycles, linear time without recursion."""
    counts = {identity: len(targets) for identity, targets in dependencies.items()}
    dependents: dict[str, set[str]] = {}
    for identity, targets in dependencies.items():
        for dependency in targets:
            dependents.setdefault(dependency, set()).add(identity)
    ready = deque(identity for identity, count in counts.items() if count == 0)
    while ready:
        identity = ready.popleft()
        for dependent in dependents.get(identity, ()):
            counts[dependent] -= 1
            if counts[dependent] == 0:
                ready.append(dependent)
    return {identity for identity, count in counts.items() if count}
