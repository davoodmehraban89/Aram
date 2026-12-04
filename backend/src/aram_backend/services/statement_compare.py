"""Compare **built** statements against the official ones (R3, booklet 2.1).

The earlier golden comparison aggregated the source workbook separately, so it
could agree with the official figures while the engine produced something else.
This module reads the persisted `StatementLine` rows that `build_statements`
wrote, so a match here is a match of the product's own output.

Figures are keyed by **(statement, note)** — note numbers are reused across
statements (BS 10 and CF 10 are different things). Amounts are exact rial in the
database and million rial in the official workbook; conversion happens once,
here, with half-up rounding (ADR-012).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.controls import OfficialComparison
from aram_backend.domain.money import round_half_up
from aram_backend.models import (
    FinancialStatement,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    StatementLine,
)
from aram_backend.services.official_parse import OfficialFigure, parse_official
from aram_backend.services.statement_build import SECTION_POLICY

_MILLION = Decimal(1_000_000)
_ZERO = Decimal(0)


@dataclass(frozen=True)
class AccountDelta:
    """One account's contribution to a note, for root-causing a difference."""

    account_code: str
    account_name: str
    rial: Decimal
    million_rounded: int
    source_rows: int


@dataclass(frozen=True)
class NoteDelta:
    statement: str
    note: str
    built_million: int | None
    official_million: int | None
    delta: int | None
    match: bool
    status: str  # matched | mismatched | missing_in_build | missing_in_official
    official_cell: str = ""
    accounts: tuple[AccountDelta, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ComparisonReport:
    year: int
    deltas: tuple[NoteDelta, ...]

    def counts(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for d in self.deltas:
            bucket = out.setdefault(d.statement, {"matched": 0, "total": 0})
            bucket["total"] += 1
            bucket["matched"] += int(d.match)
        return out


def _latest_statement(session: Session, year_id: int, code: str) -> FinancialStatement | None:
    version = session.scalar(
        select(func.max(FinancialStatement.version)).where(
            FinancialStatement.year_id == year_id, FinancialStatement.statement_type == code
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


def _account_deltas(
    session: Session, year_id: int, note: NoteDefinition, statement: str
) -> tuple[AccountDelta, ...]:
    """Per-account signed contributions, using the engine's own display rule."""
    config = note.configuration_json or {}
    sign = Decimal(SECTION_POLICY.get(statement, {}).get(str(config.get("section") or ""), 1))
    version = session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )
    if version is None:
        return ()
    codes = sorted(
        {
            r.account_code
            for r in session.scalars(
                select(MappingRule).where(
                    MappingRule.year_id == year_id, MappingRule.target_note_id == note.id
                )
            ).all()
        }
    )
    if not codes:
        return ()
    totals: dict[str, dict[str, Any]] = {}
    for balance in session.scalars(
        select(LedgerBalance).where(
            LedgerBalance.year_id == year_id,
            LedgerBalance.import_version == version,
            LedgerBalance.account_full_code.in_(codes),
        )
    ).all():
        figure = (
            balance.statement_balance if balance.statement_balance is not None else balance.closing
        )
        bucket = totals.setdefault(
            balance.account_full_code,
            {"rial": _ZERO, "rows": 0, "name": balance.account_name},
        )
        bucket["rial"] += figure * sign
        bucket["rows"] += 1
    return tuple(
        AccountDelta(
            account_code=code,
            account_name=b["name"],
            rial=b["rial"],
            million_rounded=int(round_half_up(b["rial"] / _MILLION, 0)),
            source_rows=b["rows"],
        )
        for code, b in sorted(totals.items())
    )


def compare_built_statements(
    session: Session, year_id: int, official_path: str | Path | bytes, year: int
) -> ComparisonReport:
    """Compare the persisted statement lines against the official workbook."""
    official = parse_official(official_path, year)
    by_key: dict[tuple[str, str], OfficialFigure] = {}
    for figure in official:
        if figure.kind == "equity_component":
            continue  # equity is a matrix; compared by component, not by note
        by_key[(figure.statement, figure.key)] = figure

    notes = {
        n.id: n
        for n in session.scalars(
            select(NoteDefinition).where(NoteDefinition.year_id == year_id)
        ).all()
    }
    built: dict[tuple[str, str], int] = {}
    built_notes: dict[tuple[str, str], NoteDefinition] = {}
    for code in SECTION_POLICY:
        built_statement = _latest_statement(session, year_id, code)
        if built_statement is None:
            continue
        for line in session.scalars(
            select(StatementLine).where(StatementLine.statement_id == built_statement.id)
        ).all():
            note = notes.get(line.target_note_id) if line.target_note_id else None
            if note is None:
                continue
            key = (code, note.note_number)
            million = int(round_half_up((line.mapped_total or _ZERO) / _MILLION, 0))
            built[key] = built.get(key, 0) + million
            built_notes[key] = note

    deltas: list[NoteDelta] = []
    for key in sorted(set(built) | set(by_key)):
        statement, note_number = key
        ours = built.get(key)
        official_figure = by_key.get(key)
        theirs = int(official_figure.amount) if official_figure is not None else None
        cell = (
            f"{official_figure.sheet}!R{official_figure.row}C{official_figure.column + 1}"
            if official_figure
            else ""
        )
        if ours is None:
            status, match, delta = "missing_in_build", False, None
        elif theirs is None:
            status, match, delta = "missing_in_official", False, None
        else:
            delta = ours - theirs
            match = delta == 0
            status = "matched" if match else "mismatched"
        accounts: tuple[AccountDelta, ...] = ()
        if not match and key in built_notes:
            accounts = _account_deltas(session, year_id, built_notes[key], statement)
        deltas.append(
            NoteDelta(
                statement=statement,
                note=note_number,
                built_million=ours,
                official_million=theirs,
                delta=delta,
                match=match,
                status=status,
                official_cell=cell,
                accounts=accounts,
            )
        )
    return ComparisonReport(year=year, deltas=tuple(deltas))


__all__ = [
    "AccountDelta",
    "ComparisonReport",
    "NoteDelta",
    "compare_built_statements",
    "official_comparisons",
]


def official_comparisons(report: ComparisonReport) -> tuple[OfficialComparison, ...]:
    """Feed C-13 from a built-vs-official report (R3).

    Only keys present on both sides are comparable; a note missing from either
    side is a build/coverage gap, reported by the report itself, not a figure
    difference. Amounts are million rial, as the official workbook presents.
    """
    return tuple(
        OfficialComparison(
            key=f"{d.statement}:{d.note}",
            ours=Decimal(d.built_million),
            official=Decimal(d.official_million),
        )
        for d in report.deltas
        if d.built_million is not None and d.official_million is not None
    )
