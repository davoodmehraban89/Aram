"""Bounded, thread-safe in-memory session store for the Pilot workbench.

Sessions hold only the typed model and effective mappings — never the source
workbook bytes. Everything disappears on restart by design; the durable,
reviewable artifact is the exported Excel report.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from aram_backend.pilot_engine import MappingEntry, PilotModel

MAX_SESSIONS = 32


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _mapping_summary(entry: MappingEntry | None) -> str:
    if entry is None:
        return "(بدون نگاشت)"
    return (
        f"{entry.statement}/{entry.section}/{entry.note_number}"
        + (f"/{entry.subnote_code}" if entry.subnote_code else "")
        + f" [{entry.approval_status}]"
    )


@dataclass
class PilotSession:
    id: str
    model: PilotModel
    mappings: dict[str, MappingEntry]
    source: str
    filename: str
    created_at: str = field(default_factory=_now)
    audit_trail: list[dict] = field(default_factory=list)


class UnknownSessionError(KeyError):
    pass


class UnknownAccountError(KeyError):
    pass


class UnknownTargetError(ValueError):
    pass


class InvalidApprovalError(ValueError):
    pass


class PilotSessionStore:
    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        self._sessions: dict[str, PilotSession] = {}
        self._order: list[str] = []
        self._lock = threading.RLock()
        self._max = max_sessions

    def create(self, model: PilotModel, source: str, filename: str) -> PilotSession:
        session = PilotSession(
            id=uuid.uuid4().hex,
            model=model,
            mappings=dict(model.mappings),
            source=source,
            filename=filename,
        )
        with self._lock:
            self._sessions[session.id] = session
            self._order.append(session.id)
            while len(self._order) > self._max:
                oldest = self._order.pop(0)
                self._sessions.pop(oldest, None)
        return session

    def get(self, session_id: str) -> PilotSession:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise UnknownSessionError(session_id)
        return session

    def snapshot(self, session_id: str) -> tuple[PilotSession, dict, list]:
        """Consistent copy of mappings and trail for lock-free report building."""
        session = self.get(session_id)
        with self._lock:
            return session, dict(session.mappings), list(session.audit_trail)

    def delete(self, session_id: str) -> None:
        with self._lock:
            if session_id not in self._sessions:
                raise UnknownSessionError(session_id)
            del self._sessions[session_id]
            self._order.remove(session_id)

    def set_mapping(
        self,
        session_id: str,
        account_code: str,
        *,
        statement: str,
        section: str,
        note_number: str,
        subnote_code: str = "",
        approval_status: str = "Draft",
        reviewer: str = "",
        actor: str = "workbench-user",
    ) -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            if account_code not in session.model.accounts:
                raise UnknownAccountError(account_code)
            key = (statement, section, note_number, subnote_code)
            if key not in session.model.notes:
                raise UnknownTargetError(
                    "Target statement/section/note/sub-note does not exist in Notes."
                )
            if approval_status not in {"Draft", "Reviewed", "Approved"}:
                raise InvalidApprovalError("Allowed approval statuses: Draft, Reviewed, Approved.")
            if approval_status in {"Reviewed", "Approved"} and not reviewer.strip():
                raise InvalidApprovalError(
                    "Reviewed/Approved mappings require a reviewer name as evidence."
                )
            before = session.mappings.get(account_code)
            entry = MappingEntry(
                account_code=account_code,
                statement=statement,
                section=section,
                note_number=note_number,
                subnote_code=subnote_code,
                approval_status=approval_status,
                reviewer=reviewer.strip(),
                source="workbench",
                mapping_id=f"WB-{uuid.uuid4().hex[:10]}",
            )
            session.mappings[account_code] = entry
            session.audit_trail.append({
                "at": _now(),
                "actor": actor.strip() or "workbench-user",
                "account_code": account_code,
                "action": "set_mapping",
                "before": _mapping_summary(before),
                "after": _mapping_summary(entry)
                         + (f" بازبین: {entry.reviewer}" if entry.reviewer else ""),
            })
        return session

    def clear_mapping(
        self, session_id: str, account_code: str, actor: str = "workbench-user"
    ) -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            if account_code not in session.model.accounts:
                raise UnknownAccountError(account_code)
            before = session.mappings.pop(account_code, None)
            session.audit_trail.append({
                "at": _now(),
                "actor": actor.strip() or "workbench-user",
                "account_code": account_code,
                "action": "clear_mapping",
                "before": _mapping_summary(before),
                "after": "(بدون نگاشت)",
            })
        return session


store = PilotSessionStore()
