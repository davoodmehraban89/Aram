"""Multi-period statement build wiring (booklet 3 B1-04; ADR-040/042).

Assembles the official three-column presentation — ``current``,
``prior_restatement``, ``prior_opening`` — from two built periods and a documented
:class:`RestatementSet`. This is the build-side wiring of the pure-domain contract
in ``domain/restatement.py`` (B1-04 foundation, PR #131):

* the **current** period is built from its own ledger (``build_statements``);
* the **prior** period is built *as reported* from its own ledger;
* ``prior_opening`` is the prior as-reported note total;
* ``prior_restatement`` = ``prior_opening`` + the documented restatement delta.

The restatement is owner/analyst manual input (absent from every ledger — measured
in ``docs/analysis/``); the engine applies it arithmetically and never guesses it
(§8 rules 11/13). A note absent in a period yields ``None`` for that column, never
zero. Every applied restatement entry is recorded in the hash-chained audit log.

Forensic boundary (ADR-042): the official workbook's comparative columns are a
*re-presentation* of the prior period, not its raw ledger build (e.g. 1404 BS
note 10 opening 429,540,560 vs the raw 1403 ledger 328,178,322). Reproducing those
comparative cells therefore requires the owner's documented re-presentation /
restatement deltas; the mechanism here is general and refuses to fabricate them.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.adjustment import Adjustment
from aram_backend.domain.money import round_half_up
from aram_backend.domain.prior_statement import PriorStatementImport
from aram_backend.domain.restatement import RestatementSet, three_column
from aram_backend.models import FinancialStatement, FiscalYear, StatementLine, StatementType
from aram_backend.services.audit import append_entry
from aram_backend.services.statement_build import (
    RENDERED_STATEMENTS,
    build_statements,
)

_MILLION = Decimal(1_000_000)


class MultiPeriodError(ValueError):
    """Raised when a multi-period build cannot be assembled safely."""


@dataclass(frozen=True)
class MultiPeriodResult:
    """Three-column presentation per statement: {statement: {note: {column: MR}}}."""

    columns: dict[str, dict[str, dict[str, int | None]]]
    current: tuple[FinancialStatement, ...]
    prior: tuple[FinancialStatement, ...]


def note_totals_mr(session: Session, year_id: int, stype: str) -> dict[str, int]:
    """Per-note million-rial totals from the latest built statement of a type.

    Reads the highest-version FinancialStatement for (year, type) and sums its
    lines per target note, rounding half-up to whole million rial (the display
    unit, K-2). A type with no built statement yields an empty mapping.
    """
    statement = session.scalar(
        select(FinancialStatement)
        .where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == StatementType(stype),
        )
        .order_by(FinancialStatement.version.desc())
        .limit(1)
    )
    if statement is None:
        return {}
    totals: dict[str, int] = {}
    for line in session.scalars(
        select(StatementLine).where(StatementLine.statement_id == statement.id)
    ):
        note = line.target_note
        if note is None:
            continue
        mr = int(round_half_up((line.mapped_total or Decimal(0)) / _MILLION, 0))
        totals[note.note_number] = totals.get(note.note_number, 0) + mr
    return totals


def build_multi_period(
    session: Session,
    current_year_id: int,
    prior_year_id: int,
    *,
    restatement: RestatementSet,
    statement_types: tuple[str, ...] = RENDERED_STATEMENTS,
    current_adjustments: tuple[Adjustment, ...] = (),
    prior_adjustments: tuple[Adjustment, ...] = (),
    opening_import: PriorStatementImport | None = None,
    actor: str = "",
) -> MultiPeriodResult:
    """Build two periods and assemble the documented three-column presentation.

    ``restatement.year`` must equal the prior period's fiscal year. The current
    and prior periods are each built from their own ledger (with their own
    documented adjustments). Two modes:

    * Without ``opening_import`` (legacy): the prior as-reported totals become
      ``prior_opening`` and the documented deltas produce ``prior_restatement``.
    * With ``opening_import`` (Q3): ``prior_opening`` is the documented
      opening-basis import (prior-prior year-end re-presented) and
      ``prior_restatement`` = the prior ledger build + the documented delta.

    No restatement or opening balance is invented: an empty set leaves
    ``prior_restatement`` equal to the prior build, and an absent import keeps the
    legacy basis.
    """
    prior_fy = session.get(FiscalYear, prior_year_id)
    if prior_fy is None:
        raise MultiPeriodError(f"prior fiscal year {prior_year_id} does not exist")
    if restatement.year != prior_fy.year:
        raise MultiPeriodError(
            f"restatement year {restatement.year} does not match prior period {prior_fy.year}"
        )

    current = build_statements(
        session,
        current_year_id,
        statement_types=statement_types,
        adjustments=current_adjustments,
        actor=actor,
    )
    prior = build_statements(
        session,
        prior_year_id,
        statement_types=statement_types,
        adjustments=prior_adjustments,
        actor=actor,
    )

    columns: dict[str, dict[str, dict[str, int | None]]] = {}
    for stype in statement_types:
        cur = note_totals_mr(session, current_year_id, stype)
        pri = note_totals_mr(session, prior_year_id, stype)
        opening = opening_import.column(stype) if opening_import is not None else None
        columns[stype] = three_column(cur, pri, restatement, stype, opening=opening)

    # Audit every restatement entry applied to a presented statement.
    for entry in restatement.entries:
        if entry.statement in statement_types:
            append_entry(
                session,
                action="restatement_applied",
                actor=actor,
                year_id=prior_year_id,
                payload={
                    "note": entry.note_number,
                    "statement": entry.statement,
                    "amount_mr": entry.amount_mr,
                    "reason": entry.reason,
                    "evidence": entry.evidence,
                },
            )

    # Audit the documented opening-basis import applied to each presented statement.
    if opening_import is not None:
        for line in opening_import.lines:
            if line.statement in statement_types:
                append_entry(
                    session,
                    action="prior_statement_imported",
                    actor=actor,
                    year_id=prior_year_id,
                    payload={
                        "note": line.note_number,
                        "statement": line.statement,
                        "value_mr": line.value_mr,
                        "provenance": opening_import.provenance,
                        "reason": line.reason,
                        "evidence": line.evidence,
                    },
                )

    session.flush()
    return MultiPeriodResult(columns=columns, current=current.statements, prior=prior.statements)


__all__ = [
    "MultiPeriodError",
    "MultiPeriodResult",
    "build_multi_period",
    "note_totals_mr",
]
