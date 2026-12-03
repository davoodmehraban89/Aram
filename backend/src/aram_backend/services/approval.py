"""Approval gate (Phase 2, P-09): ERROR controls block Draft -> Approved.

Approval runs the full C-01..C-04 control set over the latest ledger import and
active mappings. Any blocking ERROR refuses the transition and is reported; a
clean pass transitions the year and writes a hash-chained audit entry.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.controls import BalanceRow, ControlResult, MappingTarget, run_controls
from aram_backend.models import FiscalYear, FiscalYearStatus, LedgerBalance, MappingRule
from aram_backend.services.audit import append_entry


class ApprovalError(ValueError):
    """Raised when approval is attempted on an invalid state."""


@dataclass(frozen=True)
class ApprovalResult:
    approved: bool
    blocking: tuple[ControlResult, ...]
    controls: tuple[ControlResult, ...]


def _controls(session: Session, year_id: int) -> list[ControlResult]:
    version = session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )
    balances = (
        session.scalars(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year_id, LedgerBalance.import_version == version
            )
        ).all()
        if version is not None
        else []
    )
    rows = [
        BalanceRow(
            row_number=b.source_row,
            account_code=b.account_full_code,
            opening=b.opening,
            debit=b.debit,
            credit=b.credit,
            closing=b.closing,
        )
        for b in balances
    ]
    mappings: dict[str, list[MappingTarget]] = {}
    for rule in session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all():
        mappings.setdefault(rule.account_code, []).append(
            MappingTarget(target=str(rule.target_note_id))
        )
    return run_controls(rows, mappings)


def approve_year(session: Session, year_id: int, *, actor: str = "") -> ApprovalResult:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ApprovalError(f"fiscal year {year_id} does not exist")
    if year.status != FiscalYearStatus.DRAFT:
        raise ApprovalError(f"only a Draft year can be approved (current: {year.status.value})")

    controls = _controls(session, year_id)
    blocking = tuple(r for r in controls if r.severity == "ERROR" and not r.passed)
    if blocking:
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


__all__ = ["approve_year", "ApprovalResult", "ApprovalError"]
