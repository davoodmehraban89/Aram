"""Approval gate (Phase 2, P-09, D5): ERROR controls block Draft -> Approved.

Approval runs the FULL C-01..C-04 control set over the latest ledger import AND
the active mappings. Mappings are always passed to the controls — C-03 (no double
mapping / valid 100% split) and C-04 (unknown queue) depend on them. Any blocking
ERROR refuses the transition; a clean pass transitions the year and writes a
hash-chained audit entry. There is no path that approves while a control fails.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.controls import BalanceRow, ControlResult, MappingTarget, run_controls
from aram_backend.models import FiscalYear, FiscalYearStatus, MappingRule
from aram_backend.services.audit import append_entry
from aram_backend.services.ledger_aggregate import latest_raw_rows


class ApprovalError(ValueError):
    """Raised when approval is attempted on an invalid state."""


@dataclass(frozen=True)
class ApprovalResult:
    approved: bool
    blocking: tuple[ControlResult, ...]
    controls: tuple[ControlResult, ...]


def _load_rows(session: Session, year_id: int) -> list[BalanceRow]:
    return [
        BalanceRow(
            row_number=b.source_row,
            account_code=b.account_full_code,
            opening=b.opening,
            debit=b.debit,
            credit=b.credit,
            closing=b.closing,
        )
        for b in latest_raw_rows(session, year_id)
    ]


def _load_mappings(session: Session, year_id: int) -> dict[str, list[MappingTarget]]:
    mappings: dict[str, list[MappingTarget]] = {}
    for rule in session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all():
        mappings.setdefault(rule.account_code, []).append(
            MappingTarget(target=str(rule.target_note_id))
        )
    return mappings


def evaluate_controls(
    rows: list[BalanceRow], mappings: dict[str, list[MappingTarget]]
) -> list[ControlResult]:
    """Run every control with the mappings explicitly supplied (C-03/C-04 need them)."""
    return run_controls(rows, mappings)


def approve_year(session: Session, year_id: int, *, actor: str = "") -> ApprovalResult:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ApprovalError(f"fiscal year {year_id} does not exist")
    if year.status != FiscalYearStatus.DRAFT:
        raise ApprovalError(f"only a Draft year can be approved (current: {year.status.value})")

    rows = _load_rows(session, year_id)
    mappings = _load_mappings(session, year_id)
    controls = evaluate_controls(rows, mappings)
    blocking = tuple(r for r in controls if r.severity == "ERROR" and not r.passed)
    if blocking:
        # Hard gate: even a single ERROR blocks approval (P-09, D5).
        return ApprovalResult(approved=False, blocking=blocking, controls=tuple(controls))

    year.status = FiscalYearStatus.APPROVED
    append_entry(
        session,
        action="approve",
        actor=actor,
        year_id=year_id,
        payload={"controls": [r.code for r in controls]},
    )
    session.flush()
    return ApprovalResult(approved=True, blocking=(), controls=tuple(controls))


__all__ = ["approve_year", "evaluate_controls", "ApprovalResult", "ApprovalError"]
