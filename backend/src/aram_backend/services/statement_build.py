"""Persistent, audited statement build + drill-down lineage (Phase 1, ADR-018).

Turns imported LedgerBalance rows + active mappings/notes into versioned
FinancialStatement/StatementLine records with exact integer-rial totals and a
full lineage back to the source file/sheet/row. Display signs follow ADR-013
(debit-positive closing; display = sign x closing).
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.adjustment import Adjustment
from aram_backend.domain.display_group import (
    LEVEL_ATTR,
    DisplayGroupError,
    DisplayGrouping,
    parse_display_grouping,
)
from aram_backend.domain.money import round_half_up
from aram_backend.models import (
    FinancialStatement,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    SourceDocument,
    StatementLine,
    StatementType,
)
from aram_backend.services.audit import append_entry
from aram_backend.services.build_manifest import capture_build_manifest

_ZERO = Decimal(0)
_MILLION = Decimal(1_000_000)

# Display-line rounding unit (booklet 3 K-2, B1-02; ADR-038/039). A note's
# statement presentation is the sum of its display lines, each rounded half-up
# to million rial *before* summing. ``rounding_unit`` is pack data per note:
#   "row"   — each contributing ledger row is a display line (e.g. a cost-of-sales
#             composition whose 41 rows are the 41 printed lines); the note total
#             is sum(round_half_up(row / 1e6)) and is stored as whole million-rial.
#             A note may instead group its rows into display lines via a pack
#             ``display_group`` rule (ADR-045): each group's exact rial sum is
#             rounded half-up once, and the note total is the sum of those rounded
#             lines (e.g. printed note 7's 11 nature-of-expense lines).
#   "total" — the note total is a single display line (default; balance-sheet
#             notes); the exact rial sum is stored and rounded once at export.
# The unit is never guessed by the engine; absent it defaults to "total".
ROUNDING_UNITS = frozenset({"row", "total"})

# Display sign policy (ADR-013/018). Closing is debit-positive.
SECTION_POLICY: dict[str, dict[str, int]] = {
    "BS": {"Assets": 1, "Liabilities": -1, "Equity": -1},
    # The official income statement presents revenue positive and expenses
    # negative; the ledger is debit-positive, so both take -1 (ADR-032,
    # measured on official 1404: notes 6/7/20-3 are negative).
    "IS": {"Revenue": -1, "Expenses": -1},
    "CF": {"Operating": 1, "Investing": 1, "Financing": 1},
    "EQ": {"Equity": -1},
}
SECTION_ORDER: dict[str, list[str]] = {
    "BS": ["Assets", "Liabilities", "Equity"],
    "IS": ["Revenue", "Expenses"],
    "CF": ["Operating", "Investing", "Financing"],
    "EQ": ["Equity"],
}
STATEMENT_LABELS_FA = {
    "BS": "ترازنامه",
    "IS": "صورت سود و زیان",
    "CF": "صورت جریان‌های نقدی",
    "EQ": "صورت تغییرات حقوق مالکانه",
}
SECTION_LABELS_FA = {
    "Assets": "دارایی‌ها",
    "Liabilities": "بدهی‌ها",
    "Equity": "حقوق مالکانه",
    "Revenue": "درآمدها",
    "Expenses": "هزینه‌ها",
    "Operating": "عملیاتی",
    "Investing": "سرمایه‌گذاری",
    "Financing": "تأمین مالی",
}
RENDERED_STATEMENTS = ("BS", "IS")
ALL_STATEMENTS = ("BS", "IS", "CF", "EQ")


class StatementBuildError(ValueError):
    """Raised when a statement cannot be built safely."""


@dataclass(frozen=True)
class BuildResult:
    statements: tuple[FinancialStatement, ...]
    unmapped_accounts: tuple[str, ...]


def _effective_balance(balance: LedgerBalance) -> Decimal:
    """The figure that contributes to a statement line.

    Reclassified source rows carry only ``مانده صورت مالی`` (statement_balance)
    and leave CLOSING empty; that signed figure is authoritative for statement
    presentation (Phase 4 golden). Ordinary rows use the debit-positive closing.
    """
    if balance.statement_balance is not None:
        return balance.statement_balance
    return balance.closing


def _latest_import_version(session: Session, year_id: int) -> int | None:
    return session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )


def _latest_balances(session: Session, year_id: int) -> list[LedgerBalance]:
    version = _latest_import_version(session, year_id)
    if version is None:
        return []
    return list(
        session.scalars(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year_id,
                LedgerBalance.import_version == version,
            )
        ).all()
    )


def _next_statement_version(session: Session, year_id: int, stype: StatementType) -> int:
    current = session.scalar(
        select(func.max(FinancialStatement.version)).where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == stype,
        )
    )
    return (current or 0) + 1


def build_statements(
    session: Session,
    year_id: int,
    *,
    statement_types: tuple[str, ...] = RENDERED_STATEMENTS,
    adjustments: tuple[Adjustment, ...] = (),
    actor: str = "",
) -> BuildResult:
    """Build persisted, versioned statements for a Draft year.

    Aggregates the latest ledger import per mapped note, applies the display sign
    policy, and writes a new FinancialStatement version per requested type.
    Unmapped active accounts are surfaced (they block approval via preflight).

    Documented ``adjustments`` (B1-03, K-3) are added to their target note's
    presentation total in whole million-rial and recorded in the hash-chained
    audit log; they are never estimates and must cite evidence. A target note
    must already exist (a derived note is created with no ledger mapping).
    """
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise StatementBuildError(f"fiscal year {year_id} does not exist")

    balances = _latest_balances(session, year_id)
    notes = {
        n.id: n
        for n in session.scalars(
            select(NoteDefinition).where(NoteDefinition.year_id == year_id)
        ).all()
    }
    rules = session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all()

    account_to_notes: dict[str, list[int]] = {}
    for rule in rules:
        account_to_notes.setdefault(rule.account_code, []).append(rule.target_note_id)

    # Per-note display sign (ADR-013, corrected by ADR-032). Measurement on the
    # real 1404 ledger shows statement_balance is debit-positive like CLOSING,
    # NOT pre-signed: applying the section sign to it reproduces the official
    # balance sheet 16/16, while treating it as pre-signed flipped 7 BS notes.
    note_sign: dict[int, int] = {}
    note_rounding: dict[int, str] = {}
    note_grouping: dict[int, DisplayGrouping] = {}
    for note in notes.values():
        stype_code = str(note.configuration_json.get("statement") or "")
        section = str(note.configuration_json.get("section") or "")
        note_sign[note.id] = SECTION_POLICY.get(stype_code, {}).get(section, 1)
        unit = str(note.configuration_json.get("rounding_unit") or "total")
        if unit not in ROUNDING_UNITS:
            raise StatementBuildError(
                f"note {note.note_number}: rounding_unit {unit!r} not in {sorted(ROUNDING_UNITS)}"
            )
        note_rounding[note.id] = unit
        raw_group = note.configuration_json.get("display_group")
        if raw_group is not None:
            if unit != "row":
                raise StatementBuildError(
                    f"note {note.note_number}: display_group requires rounding_unit 'row'"
                )
            try:
                note_grouping[note.id] = parse_display_grouping(raw_group)
            except DisplayGroupError as exc:
                raise StatementBuildError(f"note {note.note_number}: {exc}") from exc

    # Resolve documented adjustments to their target note (B1-03). The target
    # must exist; a derived note (e.g. the tax charge) is created by the caller
    # with no ledger mapping, so its base total is zero before the adjustment.
    adj_by_note: dict[int, int] = {}
    for adj in adjustments:
        target = next(
            (
                n
                for n in notes.values()
                if n.note_number == adj.note_number
                and str(n.configuration_json.get("statement") or "") == adj.statement
            ),
            None,
        )
        if target is None:
            raise StatementBuildError(
                f"adjustment target note {adj.note_number} ({adj.statement}) does not exist"
            )
        adj_by_note[target.id] = adj_by_note.get(target.id, 0) + adj.amount_mr

    # Basis is a property of the import, not of a row (ADR-032): if the source
    # supplies statement balances, that column is the statement figure and rows
    # without one contribute nothing.
    has_statement_balances = any(b.statement_balance is not None for b in balances)

    note_totals: dict[int, Decimal] = {}
    # For "row"-unit notes: the running sum of per-row rounded million-rial
    # display lines (K-2). Kept separate from the exact rial sum so drill-down
    # lineage still reports the unrounded source figures.
    note_display_mr: dict[int, int] = {}
    # For grouped "row"-unit notes (ADR-045): exact rial accumulated per display
    # line key, rounded half-up once per group after the scan.
    note_group_totals: dict[int, dict[str, Decimal]] = {}
    unmapped: list[str] = []
    for balance in balances:
        targets = account_to_notes.get(balance.account_full_code, [])
        if not targets:
            if _effective_balance(balance) != _ZERO:
                unmapped.append(balance.account_full_code)
            continue
        figure = (balance.statement_balance or _ZERO) if has_statement_balances else balance.closing
        # An explicit mapping is authoritative. The source's own per-row note
        # only disambiguates an account mapped to several notes, so one account
        # feeding two notes is not double-counted (ADR-032).
        scoped = targets
        if balance.source_note and len(targets) > 1:
            matching = [
                nid
                for nid in targets
                if notes.get(nid) is not None and str(notes[nid].note_number) == balance.source_note
            ]
            if matching:
                scoped = matching
        for note_id in scoped:
            contribution = note_sign.get(note_id, 1) * figure
            note_totals[note_id] = note_totals.get(note_id, _ZERO) + contribution
            if note_rounding.get(note_id) == "row":
                grouping = note_grouping.get(note_id)
                if grouping is not None:
                    # Accumulate exact rial per display-line key; round once per
                    # group after the scan (ADR-045), not per raw ledger row.
                    code = getattr(balance, LEVEL_ATTR[grouping.level])
                    key = grouping.key(code)
                    groups = note_group_totals.setdefault(note_id, {})
                    groups[key] = groups.get(key, _ZERO) + contribution
                else:
                    # Round this display line half-up to million rial, then sum (K-2).
                    note_display_mr[note_id] = note_display_mr.get(note_id, 0) + int(
                        round_half_up(contribution / _MILLION, 0)
                    )

    # Grouped row-unit notes: each display line is its group's exact rial sum
    # rounded half-up once; the note total is the sum of those rounded lines.
    for note_id, groups in note_group_totals.items():
        note_display_mr[note_id] = sum(
            int(round_half_up(group_rial / _MILLION, 0)) for group_rial in groups.values()
        )

    built: list[FinancialStatement] = []
    for stype_code in statement_types:
        if stype_code not in SECTION_POLICY:
            raise StatementBuildError(f"unknown statement type {stype_code}")
        stype = StatementType(stype_code)
        policy = SECTION_POLICY[stype_code]
        order = SECTION_ORDER[stype_code]

        member_notes = [
            n for n in notes.values() if n.configuration_json.get("statement") == stype_code
        ]

        def _sort_key(n: NoteDefinition, order: list[str] = order) -> tuple[int, str]:
            section = str(n.configuration_json.get("section") or "")
            return (order.index(section) if section in order else len(order), n.note_number)

        member_notes.sort(key=_sort_key)

        statement = FinancialStatement(
            year_id=year_id,
            statement_type=stype,
            version=_next_statement_version(session, year_id, stype),
        )
        session.add(statement)
        session.flush()

        for line_order, note in enumerate(member_notes):
            section = note.configuration_json.get("section", "")
            sign = policy.get(section)
            if sign is None:
                raise StatementBuildError(
                    f"note {note.note_number}: section '{section}' has no sign policy for {stype_code}"
                )
            # note_totals already carries the presentation sign (applied once,
            # during accumulation, to whichever figure the row provides). For a
            # "row"-unit note the presentation total is the sum of per-line rounded
            # million-rial figures (K-2), stored as whole million-rial so the export
            # round is a no-op; "total"-unit notes keep the exact rial sum.
            if note_rounding.get(note.id) == "row":
                total = Decimal(note_display_mr.get(note.id, 0)) * _MILLION
            else:
                total = note_totals.get(note.id, _ZERO)
            # Documented adjustment (whole million-rial), applied to the
            # presentation total after the display-line rounding (B1-03, K-3).
            total += Decimal(adj_by_note.get(note.id, 0)) * _MILLION
            session.add(
                StatementLine(
                    statement_id=statement.id,
                    line_order=line_order,
                    line_label=f"{note.note_number} — {note.title}",
                    target_note_id=note.id,
                    mapped_total=total,
                )
            )
        built.append(statement)

    # Audit every adjustment applied to a built statement (who/when/why/evidence).
    for adj in adjustments:
        if adj.statement in statement_types:
            append_entry(
                session,
                action="statement_adjustment",
                actor=actor,
                year_id=year_id,
                payload={
                    "note": adj.note_number,
                    "statement": adj.statement,
                    "amount_mr": adj.amount_mr,
                    "kind": adj.kind,
                    "reason": adj.reason,
                    "evidence": adj.evidence,
                },
            )

    session.flush()
    # Capture before returning control to a caller that can edit mappings/imports.
    for statement in built:
        for line in statement.lines:
            assert line.target_note_id is not None  # every built line has a target note
            evidence = _capture_lineage(session, line)
            evidence["lineage_status"] = "captured"
            evidence["build_context"] = {
                "schema": 1,
                "engine_contract": "statement_build_v1",
                "company_id": year.company_id,
                "year_id": year_id,
                "statement_id": statement.id,
                "statement_version": statement.version,
                "import_version": _latest_import_version(session, year_id),
                "note_configuration": deepcopy(notes[line.target_note_id].configuration_json),
                "mapping_rules": [
                    {
                        "id": rule.id,
                        "version": rule.version,
                        "account_code": rule.account_code,
                        "mapping_type": rule.mapping_type,
                    }
                    for rule in rules
                    if rule.target_note_id == line.target_note_id
                ],
                "adjustments": [
                    asdict(adj)
                    for adj in adjustments
                    if adj.statement == statement.statement_type.value
                    and adj.note_number == notes[line.target_note_id].note_number
                ],
            }
            line.lineage_json = evidence
    session.flush()
    # Deferred import avoids module-level presentation/build dependency cycle.
    from aram_backend.services.statement_presentation import collect_statement_presentation

    contracts = {
        item["id"]: item
        for item in collect_statement_presentation(session, year_id, _capture_build=True)
    }
    manifest = capture_build_manifest(
        session,
        year,
        balances,
        list(notes.values()),
        list(rules),
        adjustments,
        statement_types,
        SECTION_POLICY,
    )
    for statement in built:
        contracts[statement.id]["build_manifest"] = deepcopy(manifest)
        statement.presentation_json = contracts[statement.id]
    session.flush()
    return BuildResult(statements=tuple(built), unmapped_accounts=tuple(sorted(set(unmapped))))


def drill_down(session: Session, statement_line_id: int) -> dict[str, object]:
    """Read build-time evidence only; never infer historical sources from live rows."""
    line = session.get(StatementLine, statement_line_id)
    if line is None:
        raise StatementBuildError(f"statement line {statement_line_id} does not exist")
    if line.lineage_json is not None:
        return deepcopy(line.lineage_json)
    return {
        "line_id": line.id,
        "line_label": line.line_label,
        "mapped_total": str(line.mapped_total) if line.mapped_total is not None else None,
        "note": None,
        "accounts": [],
        "lineage_status": "unknown",
    }


def _capture_lineage(session: Session, line: StatementLine) -> dict[str, object]:
    """Internal build-time collector; not a fallback for unsnapshotted lines."""
    note = line.target_note
    if note is None:
        return {"line_id": line.id, "note": None, "accounts": []}

    rules = session.scalars(select(MappingRule).where(MappingRule.target_note_id == note.id)).all()
    codes = sorted({r.account_code for r in rules})
    version = _latest_import_version(session, note.year_id)
    balances = (
        session.scalars(
            select(LedgerBalance).where(
                LedgerBalance.year_id == note.year_id,
                LedgerBalance.import_version == version,
                LedgerBalance.account_full_code.in_(codes),
            )
        ).all()
        if version is not None and codes
        else []
    )

    accounts = []
    for balance in balances:
        source = session.get(SourceDocument, balance.source_document_id)
        accounts.append(
            {
                "ledger_balance_id": balance.id,
                "import_version": balance.import_version,
                "account_full_code": balance.account_full_code,
                "account_name": balance.account_name,
                "closing": str(balance.closing),
                "statement_balance": str(balance.statement_balance)
                if balance.statement_balance is not None
                else None,
                "effective_balance": str(_effective_balance(balance)),
                "source": {
                    "document_id": source.id if source else None,
                    "filename": source.filename if source else None,
                    "file_hash": source.file_hash if source else None,
                    "sheet": balance.source_sheet,
                    "row": balance.source_row,
                },
            }
        )
    return {
        "line_id": line.id,
        "line_label": line.line_label,
        "mapped_total": str(line.mapped_total) if line.mapped_total is not None else None,
        "note": {"id": note.id, "note_number": note.note_number, "title": note.title},
        "accounts": accounts,
    }


__all__ = [
    "build_statements",
    "drill_down",
    "BuildResult",
    "StatementBuildError",
    "SECTION_POLICY",
    "SECTION_ORDER",
    "STATEMENT_LABELS_FA",
    "SECTION_LABELS_FA",
    "RENDERED_STATEMENTS",
    "ALL_STATEMENTS",
    "ROUNDING_UNITS",
]
