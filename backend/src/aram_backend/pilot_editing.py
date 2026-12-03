"""Domain rules for editing the Pilot working state.

Pure validators/constructors that raise typed errors. The session store calls
these under its lock and records every change in the audit trail. Nothing here
guesses a financial value: a manually added account's closing balance is
derived from the accounting identity opening + debit - credit, and any edit
that would break referential integrity is rejected.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from aram_backend.pilot_engine import (
    DEFERRED_STATEMENTS,
    RENDERED_STATEMENTS,
    NoteTarget,
    PilotAccount,
    PilotCompany,
)

STATEMENTS = frozenset(RENDERED_STATEMENTS) | frozenset(DEFERRED_STATEMENTS)
APPROVAL_STATUSES = frozenset({"Draft", "Reviewed", "Approved"})
ROW_STATUSES = frozenset({"Draft", "Reviewed", "Approved"})
COMPANY_STATUSES = frozenset({"Draft", "Approved", "Locked"})

# Workbench-added accounts use a reserved synthetic source-row range so they
# are never confused with real general-ledger source rows.
SYNTHETIC_SOURCE_ROW_BASE = 900_000


class EditingError(ValueError):
    """Base class for rejected edits; message is safe to show to the user."""


class DuplicateAccountError(EditingError):
    pass


class DuplicateNoteError(EditingError):
    pass


class InvalidAccountError(EditingError):
    pass


class InvalidNoteError(EditingError):
    pass


class InvalidCompanyError(EditingError):
    pass


class UnknownNoteError(EditingError):
    pass


class NoteInUseError(EditingError):
    pass


def _clean_code(value: str) -> str:
    code = (value or "").strip()
    if not code:
        raise InvalidAccountError("کد نمی‌تواند خالی باشد.")
    if code.startswith("="):
        raise InvalidAccountError("کد باید متن ساده باشد؛ فرمول ممنوع است.")
    return code


def _clean_text(value: str, field_fa: str) -> str:
    text = (value or "").strip()
    if not text:
        raise InvalidAccountError(f"{field_fa} نمی‌تواند خالی باشد.")
    return text


def parse_decimal(value, field_fa: str) -> Decimal:
    if isinstance(value, bool):
        raise InvalidAccountError(f"{field_fa} باید عدد باشد.")
    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise InvalidAccountError(f"{field_fa} یک عدد معتبر نیست.") from exc
    if not parsed.is_finite():
        raise InvalidAccountError(f"{field_fa} نمی‌تواند NaN یا بی‌نهایت باشد.")
    return parsed


def make_account(
    *,
    full_code: str,
    name: str,
    general_code: str,
    general_name: str,
    opening,
    debit,
    credit,
    source_row: int,
    row_status: str = "Draft",
    subsidiary_code: str = "",
    subsidiary_name: str = "",
) -> PilotAccount:
    """Build a validated account. Closing is derived, never invented."""
    code = _clean_code(full_code)
    account_name = _clean_text(name, "نام حساب")
    gen_code = _clean_code(general_code)
    gen_name = _clean_text(general_name, "نام حساب کل")
    if row_status not in ROW_STATUSES:
        raise InvalidAccountError("وضعیت سطر باید Draft، Reviewed یا Approved باشد.")
    if not isinstance(source_row, int) or isinstance(source_row, bool) or source_row <= 0:
        raise InvalidAccountError("سطر منبع باید یک عدد صحیح مثبت باشد.")
    opening_d = parse_decimal(opening, "مانده ابتدای دوره")
    debit_d = parse_decimal(debit, "گردش بدهکار")
    credit_d = parse_decimal(credit, "گردش بستانکار")
    closing_d = opening_d + debit_d - credit_d
    return PilotAccount(
        full_code=code,
        name=account_name,
        general_code=gen_code,
        general_name=gen_name,
        opening=opening_d,
        debit=debit_d,
        credit=credit_d,
        closing=closing_d,
        source_row=source_row,
        row_status=row_status,
        subsidiary_code=(subsidiary_code or "").strip(),
        subsidiary_name=(subsidiary_name or "").strip(),
    )


def make_note(
    *,
    statement: str,
    section: str,
    note_number: str,
    note_title: str,
    subnote_code: str = "",
    subnote_title: str = "",
) -> NoteTarget:
    statement = (statement or "").strip()
    if statement not in STATEMENTS:
        raise InvalidNoteError("صورت مالی باید BS، IS، CF یا EQ باشد.")
    section = (section or "").strip()
    if not section:
        raise InvalidNoteError("بخش صورت مالی نمی‌تواند خالی باشد.")
    number = _clean_code(note_number)
    title = _clean_text(note_title, "عنوان یادداشت")
    sub_code = (subnote_code or "").strip()
    sub_title = (subnote_title or "").strip()
    if sub_code and not sub_title:
        raise InvalidNoteError("زیریادداشت دارای کد باید عنوان هم داشته باشد.")
    return NoteTarget(
        statement=statement,
        section=section,
        note_number=number,
        note_title=title,
        subnote_code=sub_code,
        subnote_title=sub_title,
    )


def make_company(
    *,
    code: str,
    name: str,
    fiscal_year,
    currency: str = "",
    unit: str = "",
    prepared_by: str = "",
    status: str = "Draft",
) -> PilotCompany:
    clean_code = _clean_code(code)
    clean_name = _clean_text(name, "نام شرکت")
    if isinstance(fiscal_year, bool) or not isinstance(fiscal_year, int) or fiscal_year <= 0:
        raise InvalidCompanyError("سال مالی باید یک عدد صحیح مثبت باشد.")
    if status not in COMPANY_STATUSES:
        raise InvalidCompanyError("وضعیت شرکت باید Draft، Approved یا Locked باشد.")
    return PilotCompany(
        code=clean_code,
        name=clean_name,
        fiscal_year=fiscal_year,
        currency=(currency or "").strip(),
        unit=(unit or "").strip(),
        prepared_by=(prepared_by or "").strip(),
        status=status,
    )
