"""Approval gate (Phase 2, P-09, D5): ERROR controls block Draft -> Approved.

Approval runs the FULL C-01..C-15 control set over the latest ledger import, the
active mappings and the stored control context (R2, booklet 2.1). Mappings are always passed to the controls — C-03 (no double
mapping / valid 100% split) and C-04 (unknown queue) depend on them. Any blocking
ERROR refuses the transition; a clean pass transitions the year and writes a
hash-chained audit entry. There is no path that approves while a control fails.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.controls import (
    BalanceRow,
    ControlContext,
    ControlResult,
    MappingTarget,
    run_controls,
)
from aram_backend.models import FinancialStatement, FiscalYear, FiscalYearStatus
from aram_backend.services.audit import append_entry
from aram_backend.services.control_context import build_control_context, load_mappings, load_rows
from aram_backend.services.manual_input import ManualInputError, assert_no_fixture_inputs


class ApprovalError(ValueError):
    """Raised when approval is attempted on an invalid state."""


class AuditedApprovalRefusal(ApprovalError):
    """Refusal already audited; caller must commit only this explicit outcome."""


@dataclass(frozen=True)
class ApprovalResult:
    approved: bool
    blocking: tuple[ControlResult, ...]
    controls: tuple[ControlResult, ...]


def evaluate_controls(
    rows: list[BalanceRow],
    mappings: dict[str, list[MappingTarget]],
    context: ControlContext | None = None,
) -> list[ControlResult]:
    """Run every control. Without a context the C-05..C-15 set reports «اجرا نشد»
    and blocks, so an incomplete control set can never approve a year."""
    return run_controls(rows, mappings, context)


def approve_year(session: Session, year_id: int, *, actor: str = "") -> ApprovalResult:
    from aram_backend.approval_guard import lock_approval_inputs

    lock_approval_inputs(session, year_id)
    year = session.get(FiscalYear, year_id, populate_existing=True)
    if year is None:
        raise ApprovalError(f"fiscal year {year_id} does not exist")
    if year.status != FiscalYearStatus.DRAFT:
        raise ApprovalError(f"only a Draft year can be approved (current: {year.status.value})")

    # Q2 hard gate: a real year must not be approved on official-workbook fixture
    # inputs (golden/demo transcription). Real owner evidence is required. The
    # refusal is audited like a control block; no state changes.
    try:
        assert_no_fixture_inputs(session, year_id)
    except ManualInputError as exc:
        append_entry(
            session,
            action="approve",
            actor=actor,
            year_id=year_id,
            retain_payload=True,
            payload={
                "approved": False,
                "reason": "official_workbook_fixture_present",
                "statement_versions": [
                    {"id": statement.id, "version": statement.version}
                    for statement in session.scalars(
                        select(FinancialStatement)
                        .where(FinancialStatement.year_id == year_id)
                        .order_by(FinancialStatement.id)
                    )
                ],
            },
        )
        session.flush()
        raise AuditedApprovalRefusal(str(exc)) from exc

    rows = load_rows(session, year_id)
    mappings = load_mappings(session, year_id)
    controls = evaluate_controls(rows, mappings, build_control_context(session, year_id))
    blocking = tuple(r for r in controls if r.severity == "ERROR" and not r.passed)
    if blocking:
        # Hard gate: even a single ERROR blocks approval (P-09, D5). The refused
        # decision is audited too (R2): who tried, and which controls stopped it.
        append_entry(
            session,
            action="approve",
            actor=actor,
            year_id=year_id,
            payload={
                "approved": False,
                "blocking": [r.code for r in blocking],
                "unrun": [r.code for r in blocking if not r.ran],
            },
        )
        session.flush()
        return ApprovalResult(approved=False, blocking=blocking, controls=tuple(controls))

    from aram_backend.services.approval_freshness import stale_build_reason

    reason = stale_build_reason(session, year)
    if reason:
        append_entry(
            session,
            action="approve",
            actor=actor,
            year_id=year_id,
            retain_payload=True,
            payload={
                "approved": False,
                "reason": reason,
                "message": "Rebuild statements from current inputs before approval",
                "statement_versions": [
                    {"id": statement.id, "version": statement.version}
                    for statement in session.scalars(
                        select(FinancialStatement)
                        .where(FinancialStatement.year_id == year_id)
                        .order_by(FinancialStatement.id)
                    )
                ],
            },
        )
        session.flush()
        raise AuditedApprovalRefusal(
            "Build inputs changed or attestation unavailable; rebuild before approval"
        )

    year.status = FiscalYearStatus.APPROVED
    append_entry(
        session,
        action="approve",
        actor=actor,
        year_id=year_id,
        payload={"approved": True, "controls": [r.code for r in controls]},
    )
    session.flush()
    return ApprovalResult(approved=True, blocking=(), controls=tuple(controls))


__all__ = ["approve_year", "evaluate_controls", "ApprovalResult", "ApprovalError"]
