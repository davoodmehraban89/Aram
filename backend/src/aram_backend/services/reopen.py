"""Controlled reopen and lock workflow (Phase 7, D-07, ADR-016).

A LOCKED year is immutable. Reopening it requires an approved ``ReopenRequest``;
the ORM guard and the DB trigger both enforce this, so there is no bypass path.
Reopening transitions LOCKED -> APPROVED (never edits locked rows in place); a
subsequent build versions the output. Locking transitions APPROVED -> LOCKED.
Every step writes a hash-chained audit entry attributed to the actor.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.models import FiscalYear, FiscalYearStatus, ReopenRequest
from aram_backend.services.audit import append_entry


class ReopenError(ValueError):
    """Raised when a reopen/lock operation is attempted on an invalid state."""


def request_reopen(
    session: Session, year_id: int, *, reason: str, requested_by: str = ""
) -> ReopenRequest:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ReopenError(f"fiscal year {year_id} does not exist")
    if year.status != FiscalYearStatus.LOCKED:
        raise ReopenError(f"only a Locked year can be reopened (current: {year.status.value})")
    if not reason.strip():
        raise ReopenError("a reason is required to reopen a locked year")
    request = ReopenRequest(
        year_id=year_id, reason=reason.strip(), requested_by=requested_by, status="pending"
    )
    session.add(request)
    session.flush()
    append_entry(
        session,
        action="reopen.request",
        actor=requested_by,
        year_id=year_id,
        payload={"request_id": request.id, "reason": request.reason},
    )
    return request


def approve_reopen(session: Session, request_id: int, *, approved_by: str = "") -> ReopenRequest:
    request = session.get(ReopenRequest, request_id)
    if request is None:
        raise ReopenError(f"reopen request {request_id} does not exist")
    if request.status != "pending":
        raise ReopenError(f"only a pending request can be approved (current: {request.status})")
    request.status = "approved"
    request.approved_by = approved_by
    session.flush()
    append_entry(
        session,
        action="reopen.approve",
        actor=approved_by,
        year_id=request.year_id,
        payload={"request_id": request.id},
    )
    return request


def reopen_year(session: Session, year_id: int, *, actor: str = "") -> FiscalYear:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ReopenError(f"fiscal year {year_id} does not exist")
    if year.status != FiscalYearStatus.LOCKED:
        raise ReopenError(f"only a Locked year can be reopened (current: {year.status.value})")
    approved = session.scalar(
        select(ReopenRequest.id).where(
            ReopenRequest.year_id == year_id, ReopenRequest.status == "approved"
        )
    )
    if approved is None:
        raise ReopenError("reopening requires an approved reopen request")
    # The ORM guard + DB trigger re-check the approved request on transition.
    year.status = FiscalYearStatus.APPROVED
    session.flush()
    append_entry(
        session, action="reopen", actor=actor, year_id=year_id, payload={"request_id": approved}
    )
    return year


def lock_year(session: Session, year_id: int, *, actor: str = "") -> FiscalYear:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ReopenError(f"fiscal year {year_id} does not exist")
    if year.status != FiscalYearStatus.APPROVED:
        raise ReopenError(f"only an Approved year can be locked (current: {year.status.value})")
    year.status = FiscalYearStatus.LOCKED
    session.flush()
    append_entry(session, action="lock", actor=actor, year_id=year_id, payload={})
    return year


def list_reopen_requests(session: Session, year_id: int) -> list[ReopenRequest]:
    return list(
        session.scalars(
            select(ReopenRequest).where(ReopenRequest.year_id == year_id).order_by(ReopenRequest.id)
        ).all()
    )


__all__ = [
    "ReopenError",
    "request_reopen",
    "approve_reopen",
    "reopen_year",
    "lock_year",
    "list_reopen_requests",
]
