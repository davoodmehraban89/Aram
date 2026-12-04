"""Gather the inputs C-05..C-15 need from stored data (R2, booklet 2.1).

Nothing is guessed. Where the year genuinely lacks an input — no prior year, no
built statement, no designated retained-earnings or cash note — the corresponding
field stays ``None`` so the control reports «اجرا نشد: دلیل» and blocks approval.

Two note roles are read from ``NoteDefinition.configuration_json``:

- ``role="retained_earnings"`` on an EQ note designates the retained-earnings note
  used by C-08.
- ``role="cash"`` on a BS note designates the cash note used by C-10.

They are explicit data, never inferred from a title or a note number.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.controls import (
    BalanceRow,
    ControlContext,
    EquityMovement,
    MappingTarget,
    OfficialComparison,
)
from aram_backend.models import (
    AccountVersion,
    FinancialStatement,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    StatementLine,
)
from aram_backend.services.statement_build import SECTION_POLICY

_ZERO = Decimal(0)


def load_rows(session: Session, year_id: int) -> list[BalanceRow]:
    """Latest import version of the raw ledger rows for the year."""
    version = session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )
    if version is None:
        return []
    balances = session.scalars(
        select(LedgerBalance).where(
            LedgerBalance.year_id == year_id, LedgerBalance.import_version == version
        )
    ).all()
    return [
        BalanceRow(
            row_number=b.source_row,
            account_code=b.account_full_code,
            opening=b.opening,
            debit=b.debit,
            credit=b.credit,
            closing=b.closing,
            statement_balance=b.statement_balance,
            source_note=b.source_note,
        )
        for b in balances
    ]


def load_mappings(session: Session, year_id: int) -> dict[str, list[MappingTarget]]:
    mappings: dict[str, list[MappingTarget]] = {}
    for rule in session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all():
        mappings.setdefault(rule.account_code, []).append(
            MappingTarget(target=str(rule.target_note_id))
        )
    return mappings


def _latest_statement(session: Session, year_id: int, code: str) -> FinancialStatement | None:
    version = session.scalar(
        select(func.max(FinancialStatement.version)).where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == code,
        )
    )
    if version is None:
        return None
    return session.scalar(
        select(FinancialStatement).where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == code,
            FinancialStatement.version == version,
        )
    )


def _notes(session: Session, year_id: int) -> dict[int, NoteDefinition]:
    return {
        n.id: n
        for n in session.scalars(
            select(NoteDefinition).where(NoteDefinition.year_id == year_id)
        ).all()
    }


def _prior_closing(session: Session, year: FiscalYear) -> dict[str, Decimal] | None:
    prior = session.scalar(
        select(FiscalYear).where(
            FiscalYear.company_id == year.company_id, FiscalYear.year == year.year - 1
        )
    )
    if prior is None:
        return None
    totals: dict[str, Decimal] = {}
    for row in load_rows(session, prior.id):
        totals[row.account_code] = totals.get(row.account_code, _ZERO) + row.closing
    return totals


def _signed_account_totals(
    rows: list[BalanceRow],
    mappings: dict[str, list[MappingTarget]],
    notes: dict[int, NoteDefinition],
    statement: str,
    basis: str = "auto",
) -> tuple[dict[str, dict[str, Decimal]], dict[str, str]]:
    """Per-note signed totals for one statement, plus each note's section."""
    policy = SECTION_POLICY.get(statement, {})
    totals: dict[str, dict[str, Decimal]] = {}
    sections: dict[str, str] = {}
    note_by_id = {str(nid): n for nid, n in notes.items()}
    for row in rows:
        for target in mappings.get(row.account_code, []):
            note = note_by_id.get(target.target)
            if note is None:
                continue
            config = note.configuration_json or {}
            if str(config.get("statement") or "") != statement:
                continue
            section = str(config.get("section") or "")
            sign = Decimal(policy.get(section, 1))
            key = f"{statement}:{note.note_number}"
            bucket = totals.setdefault(key, {"opening": _ZERO, "changes": _ZERO, "closing": _ZERO})
            # Same rule as build_statements: a reclassified row's presentation
            # figure is authoritative and already signed (ADR-013/018).
            bucket["opening"] += row.opening * sign
            bucket["changes"] += (row.debit - row.credit) * sign
            bucket["closing"] += row.display(sign, basis)
            sections[key] = section
    return totals, sections


def build_control_context(
    session: Session,
    year_id: int,
    *,
    mode: str = "ui",
    official: tuple[OfficialComparison, ...] | None = None,
) -> ControlContext:
    """Collect every available input; leave the rest ``None`` (fail-closed)."""
    year = session.get(FiscalYear, year_id)
    if year is None:
        return ControlContext(mode=mode)
    rows = load_rows(session, year_id)
    mappings = load_mappings(session, year_id)
    notes = _notes(session, year_id)

    basis = "statement_balance" if any(r.statement_balance is not None for r in rows) else "closing"
    bs_totals, bs_sections_by_key = _signed_account_totals(rows, mappings, notes, "BS", basis)
    is_totals, is_sections_by_key = _signed_account_totals(rows, mappings, notes, "IS", basis)
    eq_totals, _ = _signed_account_totals(rows, mappings, notes, "EQ", basis)
    cf_totals, _ = _signed_account_totals(rows, mappings, notes, "CF", basis)

    bs_sections: dict[str, Decimal] | None = None
    if _latest_statement(session, year_id, "BS") is not None and bs_totals:
        accumulated: dict[str, Decimal] = {}
        for key, bucket in bs_totals.items():
            section = bs_sections_by_key[key]
            accumulated[section] = accumulated.get(section, _ZERO) + bucket["closing"]
        bs_sections = accumulated

    line_totals: dict[str, Decimal] | None = None
    note_totals: dict[str, Decimal] | None = None
    if any(_latest_statement(session, year_id, c) is not None for c in ("BS", "IS")):
        lines_by_key: dict[str, Decimal] = {}
        for code in ("BS", "IS", "CF", "EQ"):
            statement = _latest_statement(session, year_id, code)
            if statement is None:
                continue
            for line in session.scalars(
                select(StatementLine).where(StatementLine.statement_id == statement.id)
            ).all():
                note = notes.get(line.target_note_id) if line.target_note_id else None
                if note is None:
                    continue
                key = f"{code}:{note.note_number}"
                lines_by_key[key] = lines_by_key.get(key, _ZERO) + (line.mapped_total or _ZERO)
        line_totals = lines_by_key
        note_totals = {
            key: bucket["closing"]
            for key, bucket in {**bs_totals, **is_totals, **eq_totals, **cf_totals}.items()
        }

    is_net_profit: Decimal | None = None
    if is_totals:
        # Every IS line is already presentation-signed (expenses negative), so
        # the net result is their sum — not revenue minus expenses (ADR-032).
        is_net_profit = sum((b["closing"] for b in is_totals.values()), _ZERO)

    retained_note = next(
        (
            n
            for n in notes.values()
            if (n.configuration_json or {}).get("role") == "retained_earnings"
        ),
        None,
    )
    eq_retained_change: Decimal | None = None
    if retained_note is not None:
        for prefix, table in (("EQ", eq_totals), ("BS", bs_totals)):
            retained = table.get(f"{prefix}:{retained_note.note_number}")
            if retained is not None:
                eq_retained_change = retained["changes"]
                break

    # Equity movements are the notes explicitly sectioned "Equity" (BS or EQ) —
    # never inferred from a title. No such note means C-09 cannot run.
    equity_buckets: dict[str, dict[str, Decimal]] = {}
    for _prefix, table, sections in (
        ("EQ", eq_totals, None),
        ("BS", bs_totals, bs_sections_by_key),
    ):
        for key, bucket in table.items():
            section = sections[key] if sections is not None else "Equity"
            if section == "Equity":
                equity_buckets[key] = bucket
    eq_movements: tuple[EquityMovement, ...] | None = None
    if equity_buckets:
        eq_movements = tuple(
            EquityMovement(
                label=key, opening=b["opening"], changes=b["changes"], closing=b["closing"]
            )
            for key, b in sorted(equity_buckets.items())
        )

    cash_note = next(
        (n for n in notes.values() if (n.configuration_json or {}).get("role") == "cash"), None
    )
    cash_opening: Decimal | None = None
    cash_closing: Decimal | None = None
    if cash_note is not None:
        cash = bs_totals.get(f"BS:{cash_note.note_number}")
        if cash is not None:
            cash_opening, cash_closing = cash["opening"], cash["closing"]

    cf_net_change: Decimal | None = None
    if cf_totals:
        cf_net_change = sum((b["changes"] for b in cf_totals.values()), _ZERO)

    # The chart is what the year actually declares: registered account versions,
    # the ledger's own account codes, and the general ("kol") codes each ledger row
    # carries. A parent is "existing" when the source declares it; the sum check
    # only applies when the ledger also posts the parent itself (booklet 1 §7).
    codes = {
        c
        for (c,) in session.execute(
            select(AccountVersion.account_code).where(AccountVersion.year_id == year_id)
        ).all()
    }
    codes.update(row.account_code for row in rows)
    codes.update(
        g
        for (g,) in session.execute(
            select(LedgerBalance.general_code).where(LedgerBalance.year_id == year_id).distinct()
        ).all()
        if g
    )
    natures = {
        code: (nature or "")
        for code, nature in session.execute(
            select(AccountVersion.account_code, AccountVersion.nature).where(
                AccountVersion.year_id == year_id
            )
        ).all()
    }

    return ControlContext(
        prior_closing=_prior_closing(session, year),
        bs_sections=bs_sections,
        note_totals=note_totals,
        line_totals=line_totals,
        is_net_profit=is_net_profit,
        eq_retained_change=eq_retained_change,
        eq_movements=eq_movements,
        cf_net_change=cf_net_change,
        cash_opening=cash_opening,
        cash_closing=cash_closing,
        known_codes=frozenset(codes) if codes else None,
        natures=natures or None,
        note_ids=frozenset(str(nid) for nid in notes) if notes else None,
        official=official,
        mode=mode,
        basis=basis,
    )


__all__ = ["build_control_context", "load_mappings", "load_rows"]
