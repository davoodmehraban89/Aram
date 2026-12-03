"""Bounded, thread-safe in-memory session store for the Pilot workbench.

Each session holds a mutable WorkingModel (company, accounts, notes, mappings)
plus an append-only audit trail. Source workbook bytes are never retained.
Everything disappears on restart by design; the durable artifacts are the
exported Excel report and the re-uploadable "save workspace" workbook.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from aram_backend.pilot_editing import (
    SYNTHETIC_SOURCE_ROW_BASE,
    DuplicateAccountError,
    DuplicateNoteError,
    NoteInUseError,
    UnknownNoteError,
    make_account,
)
from aram_backend.pilot_engine import (
    MappingEntry,
    NoteTarget,
    PilotAccount,
    PilotCompany,
    PilotModel,
    WorkingModel,
)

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


def _account_summary(account: PilotAccount | None) -> str:
    if account is None:
        return "(حذف شد)"
    return f"{account.full_code} {account.name} | مانده {account.closing}"


def _note_summary(note: NoteTarget | None) -> str:
    if note is None:
        return "(حذف شد)"
    return (
        f"{note.statement}/{note.section}/{note.note_number}"
        + (f"/{note.subnote_code}" if note.subnote_code else "")
        + f" — {note.note_title}"
    )


def _company_summary(company: PilotCompany) -> str:
    return f"{company.code} {company.name} | سال {company.fiscal_year} | {company.unit}"


@dataclass
class PilotSession:
    id: str
    working: WorkingModel
    source: str
    filename: str
    created_at: str = field(default_factory=_now)
    audit_trail: list[dict] = field(default_factory=list)
    synthetic_counter: int = 0

    # Compatibility surface: report/table/export functions accept WorkingModel.
    @property
    def model(self) -> WorkingModel:
        return self.working

    @property
    def mappings(self) -> dict[str, MappingEntry]:
        return self.working.mappings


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

    # ------------------------------------------------------------------ core
    def create(self, model: PilotModel, source: str, filename: str) -> PilotSession:
        session = PilotSession(
            id=uuid.uuid4().hex,
            working=WorkingModel.from_model(model),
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

    def snapshot(self, session_id: str) -> tuple[PilotSession, WorkingModel, list]:
        """Consistent working-model copy + trail for lock-free report building."""
        session = self.get(session_id)
        with self._lock:
            return session, session.working.copy(), list(session.audit_trail)

    def delete(self, session_id: str) -> None:
        with self._lock:
            if session_id not in self._sessions:
                raise UnknownSessionError(session_id)
            del self._sessions[session_id]
            self._order.remove(session_id)

    def _audit(self, session: PilotSession, actor: str, account_code: str,
               action: str, before: str, after: str) -> None:
        session.audit_trail.append({
            "at": _now(),
            "actor": actor.strip() or "workbench-user",
            "account_code": account_code,
            "action": action,
            "before": before,
            "after": after,
        })

    # -------------------------------------------------------------- mappings
    def set_mapping(
        self, session_id: str, account_code: str, *, statement: str, section: str,
        note_number: str, subnote_code: str = "", approval_status: str = "Draft",
        reviewer: str = "", actor: str = "workbench-user",
    ) -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            if account_code not in session.working.accounts:
                raise UnknownAccountError(account_code)
            key = (statement, section, note_number, subnote_code)
            if key not in session.working.notes:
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
                account_code=account_code, statement=statement, section=section,
                note_number=note_number, subnote_code=subnote_code,
                approval_status=approval_status, reviewer=reviewer.strip(),
                source="workbench", mapping_id=f"WB-{uuid.uuid4().hex[:10]}",
            )
            session.mappings[account_code] = entry
            session.working.conflicts.pop(account_code, None)
            self._audit(session, actor, account_code, "set_mapping",
                        _mapping_summary(before),
                        _mapping_summary(entry)
                        + (f" بازبین: {entry.reviewer}" if entry.reviewer else ""))
        return session

    def clear_mapping(self, session_id: str, account_code: str,
                      actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            if account_code not in session.working.accounts:
                raise UnknownAccountError(account_code)
            before = session.mappings.pop(account_code, None)
            self._audit(session, actor, account_code, "clear_mapping",
                        _mapping_summary(before), "(بدون نگاشت)")
        return session

    # -------------------------------------------------------------- accounts
    def add_account(
        self, session_id: str, *, full_code: str, name: str, general_code: str,
        general_name: str, opening, debit, credit, source_row: int | None = None,
        row_status: str = "Draft", subsidiary_code: str = "", subsidiary_name: str = "",
        actor: str = "workbench-user",
    ) -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            code = (full_code or "").strip()
            if code in session.working.accounts:
                raise DuplicateAccountError(f"حساب با کد {code} از قبل وجود دارد.")
            if source_row is None:
                session.synthetic_counter += 1
                source_row = SYNTHETIC_SOURCE_ROW_BASE + session.synthetic_counter
            account = make_account(
                full_code=code, name=name, general_code=general_code,
                general_name=general_name, opening=opening, debit=debit, credit=credit,
                source_row=source_row, row_status=row_status,
                subsidiary_code=subsidiary_code, subsidiary_name=subsidiary_name,
            )
            session.working.accounts[account.full_code] = account
            session.working.accounts = dict(sorted(session.working.accounts.items()))
            self._audit(session, actor, account.full_code, "add_account",
                        "(وجود نداشت)", _account_summary(account))
        return session

    def update_account(
        self, session_id: str, code: str, *, name: str, general_code: str,
        general_name: str, opening, debit, credit, row_status: str = "Draft",
        subsidiary_code: str = "", subsidiary_name: str = "",
        actor: str = "workbench-user",
    ) -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            existing = session.working.accounts.get(code)
            if existing is None:
                raise UnknownAccountError(code)
            account = make_account(
                full_code=code, name=name, general_code=general_code,
                general_name=general_name, opening=opening, debit=debit, credit=credit,
                source_row=existing.source_row, row_status=row_status,
                subsidiary_code=subsidiary_code, subsidiary_name=subsidiary_name,
            )
            session.working.accounts[code] = account
            self._audit(session, actor, code, "update_account",
                        _account_summary(existing), _account_summary(account))
        return session

    def rename_account(self, session_id: str, old_code: str, new_code: str,
                       actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            existing = session.working.accounts.get(old_code)
            if existing is None:
                raise UnknownAccountError(old_code)
            new_code = (new_code or "").strip()
            if not new_code or new_code.startswith("="):
                raise DuplicateAccountError("کد جدید باید متن ساده و غیرخالی باشد.")
            if new_code != old_code and new_code in session.working.accounts:
                raise DuplicateAccountError(f"حساب با کد {new_code} از قبل وجود دارد.")
            from dataclasses import replace
            renamed = replace(existing, full_code=new_code)
            del session.working.accounts[old_code]
            session.working.accounts[new_code] = renamed
            session.working.accounts = dict(sorted(session.working.accounts.items()))
            mapping = session.mappings.pop(old_code, None)
            if mapping is not None:
                session.mappings[new_code] = replace(mapping, account_code=new_code)
            conflict = session.working.conflicts.pop(old_code, None)
            if conflict is not None:
                session.working.conflicts[new_code] = tuple(
                    replace(item, account_code=new_code) for item in conflict
                )
            self._audit(session, actor, new_code, "rename_account",
                        f"کد قبلی: {old_code}", f"کد جدید: {new_code} (نگاشت منتقل شد)")
        return session

    def delete_account(self, session_id: str, code: str,
                       actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            existing = session.working.accounts.pop(code, None)
            if existing is None:
                raise UnknownAccountError(code)
            session.mappings.pop(code, None)
            session.working.conflicts.pop(code, None)
            self._audit(session, actor, code, "delete_account",
                        _account_summary(existing), "(حذف شد)")
        return session

    # ----------------------------------------------------------------- notes
    def add_note(self, session_id: str, note: NoteTarget,
                 actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            if note.key in session.working.notes:
                raise DuplicateNoteError("این یادداشت/زیریادداشت از قبل وجود دارد.")
            session.working.notes[note.key] = note
            self._audit(session, actor, "", "add_note", "(وجود نداشت)", _note_summary(note))
        return session

    def update_note(self, session_id: str, key: tuple, note: NoteTarget,
                    actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            existing = session.working.notes.get(key)
            if existing is None:
                raise UnknownNoteError("یادداشت مورد نظر یافت نشد.")
            if note.key != key:
                raise UnknownNoteError("کلید یادداشت قابل تغییر نیست؛ فقط عنوان ویرایش می‌شود.")
            session.working.notes[key] = note
            self._audit(session, actor, "", "update_note",
                        _note_summary(existing), _note_summary(note))
        return session

    def delete_note(self, session_id: str, key: tuple,
                    actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            existing = session.working.notes.get(key)
            if existing is None:
                raise UnknownNoteError("یادداشت مورد نظر یافت نشد.")
            in_use = [code for code, m in session.mappings.items() if m.target_key == key]
            if in_use:
                raise NoteInUseError(
                    f"این یادداشت مقصد {len(in_use)} نگاشت است؛ ابتدا نگاشت‌ها را جابه‌جا کنید."
                )
            del session.working.notes[key]
            self._audit(session, actor, "", "delete_note", _note_summary(existing), "(حذف شد)")
        return session

    # --------------------------------------------------------------- company
    def update_company(self, session_id: str, company: PilotCompany,
                       actor: str = "workbench-user") -> PilotSession:
        session = self.get(session_id)
        with self._lock:
            before = session.working.company
            session.working.company = company
            self._audit(session, actor, "", "update_company",
                        _company_summary(before), _company_summary(company))
        return session


store = PilotSessionStore()
