"""HTTP API for the Pilot workbench (in-memory, audit-friendly, fail-closed)."""

from __future__ import annotations

import re
from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from aram_backend.auth import current_user, require_launch
from aram_backend.pilot_demo import build_demo_workbook
from aram_backend.pilot_editing import (
    DuplicateAccountError,
    DuplicateNoteError,
    EditingError,
    InvalidCompanyError,
    NoteInUseError,
    UnknownNoteError,
    make_company,
    make_note,
)
from aram_backend.pilot_engine import (
    DEFERRED_STATEMENTS,
    RENDERED_STATEMENTS,
    SECTION_LABELS_FA,
    SECTION_POLICY,
    STATEMENT_LABELS_FA,
    PilotModelError,
    accounts_table,
    build_report,
    export_report_workbook,
    export_working_workbook,
    notes_table,
    parse_pilot_model,
)
from aram_backend.pilot_store import (
    InvalidApprovalError,
    UnknownAccountError,
    UnknownSessionError,
    UnknownTargetError,
    store,
)

# R1 (booklet 2.1): the legacy pilot workbench is NOT mounted in the app any more
# (see main.py). Should it ever be mounted again, it carries the same single
# authentication dependency as every other surface — it can never be anonymous.
router = APIRouter(
    prefix="/api/v1/pilot",
    tags=["pilot-workbench"],
    dependencies=[Depends(require_launch), Depends(current_user)],
)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

Amount = str | int | float


class MappingUpdate(BaseModel):
    statement: str = Field(min_length=1)
    section: str = Field(min_length=1)
    note_number: str = Field(min_length=1)
    subnote_code: str = ""
    approval_status: str = "Draft"
    reviewer: str = ""
    actor: str = ""


class AccountCreate(BaseModel):
    full_code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    general_code: str = Field(min_length=1)
    general_name: str = Field(min_length=1)
    opening: Amount = "0"
    debit: Amount = "0"
    credit: Amount = "0"
    source_row: int | None = None
    row_status: str = "Draft"
    subsidiary_code: str = ""
    subsidiary_name: str = ""
    actor: str = ""


class AccountUpdate(BaseModel):
    name: str = Field(min_length=1)
    general_code: str = Field(min_length=1)
    general_name: str = Field(min_length=1)
    opening: Amount = "0"
    debit: Amount = "0"
    credit: Amount = "0"
    row_status: str = "Draft"
    subsidiary_code: str = ""
    subsidiary_name: str = ""
    actor: str = ""


class AccountRename(BaseModel):
    new_code: str = Field(min_length=1)
    actor: str = ""


class NoteCreate(BaseModel):
    statement: str = Field(min_length=1)
    section: str = Field(min_length=1)
    note_number: str = Field(min_length=1)
    note_title: str = Field(min_length=1)
    subnote_code: str = ""
    subnote_title: str = ""
    actor: str = ""


class NoteUpdate(BaseModel):
    statement: str = Field(min_length=1)
    section: str = Field(min_length=1)
    note_number: str = Field(min_length=1)
    subnote_code: str = ""
    note_title: str = Field(min_length=1)
    subnote_title: str = ""
    actor: str = ""


class CompanyUpdate(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    fiscal_year: int
    currency: str = ""
    unit: str = ""
    prepared_by: str = ""
    status: str = "Draft"
    actor: str = ""


def _issues_payload(exc: PilotModelError) -> list[dict]:
    return [
        {
            "severity": issue.severity, "code": issue.code, "sheet": issue.sheet,
            "row": issue.row, "field": issue.field, "message": issue.message,
        }
        for issue in exc.issues
    ]


def _session_payload(session_id: str) -> dict:
    session, working, trail = store.snapshot(session_id)
    report = build_report(working, working.mappings)
    return {
        "session": {
            "id": session.id, "created_at": session.created_at,
            "source": session.source, "filename": session.filename,
        },
        "report": report,
        "accounts": accounts_table(working, working.mappings),
        "notes": notes_table(working),
        "audit_trail": trail,
    }


def _create_session(data: bytes, source: str, filename: str) -> dict:
    try:
        model = parse_pilot_model(data)
    except PilotModelError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "فایل با قرارداد پایلوت v0.1 سازگار نیست؛ خطاهای زیر را رفع کنید.",
                "issues": _issues_payload(exc),
            },
        ) from exc
    session = store.create(model, source=source, filename=filename)
    return _session_payload(session.id)


def _get_session_or_404(session_id: str):
    try:
        return store.get(session_id)
    except UnknownSessionError as exc:
        raise HTTPException(404, detail={"message": "جلسه یافت نشد؛ دوباره فایل را وارد کنید."}) from exc


def _editing_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (UnknownAccountError, UnknownNoteError)):
        return HTTPException(404, detail={"message": str(exc) or "مورد یافت نشد."})
    if isinstance(exc, NoteInUseError):
        return HTTPException(409, detail={"message": str(exc)})
    if isinstance(exc, (DuplicateAccountError, DuplicateNoteError)):
        return HTTPException(409, detail={"message": str(exc)})
    if isinstance(exc, (EditingError, InvalidApprovalError, UnknownTargetError, InvalidCompanyError)):
        return HTTPException(422, detail={"message": str(exc)})
    raise exc


@router.get("/meta")
def pilot_meta() -> dict:
    return {
        "rendered_statements": list(RENDERED_STATEMENTS),
        "deferred_statements": list(DEFERRED_STATEMENTS),
        "statement_labels_fa": STATEMENT_LABELS_FA,
        "section_policy": SECTION_POLICY,
        "section_labels_fa": SECTION_LABELS_FA,
        "contract": "Pilot workbook v0.1",
        "disclaimer_fa": "خروجی این ابزار پیش‌نویس کاری برای بررسی است، نه صورت مالی رسمی.",
    }


@router.post("/sessions")
async def create_session_from_upload(file: UploadFile = File(...)) -> dict:
    filename = file.filename or "upload.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(422, detail={"message": "فقط فایل .xlsx پذیرفته می‌شود."})
    data = await file.read()
    if not data:
        raise HTTPException(422, detail={"message": "فایل خالی است."})
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, detail={"message": "حداکثر حجم مجاز ۲۵ مگابایت است."})
    return _create_session(data, source="upload", filename=filename)


@router.post("/demo")
def create_demo_session() -> dict:
    return _create_session(
        build_demo_workbook(), source="demo", filename="aram-synthetic-demo.xlsx"
    )


@router.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    _get_session_or_404(session_id)
    return _session_payload(session_id)


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    _get_session_or_404(session_id)
    store.delete(session_id)
    return {"deleted": session_id}


# ------------------------------------------------------------------ mappings
@router.put("/sessions/{session_id}/mappings/{account_code}")
def set_mapping(session_id: str, account_code: str, update: MappingUpdate) -> dict:
    _get_session_or_404(session_id)
    try:
        store.set_mapping(
            session_id, account_code,
            statement=update.statement.strip(), section=update.section.strip(),
            note_number=update.note_number.strip(), subnote_code=update.subnote_code.strip(),
            approval_status=update.approval_status, reviewer=update.reviewer, actor=update.actor,
        )
    except (UnknownAccountError, UnknownTargetError, InvalidApprovalError) as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


@router.delete("/sessions/{session_id}/mappings/{account_code}")
def clear_mapping(session_id: str, account_code: str, actor: str = Query(default="")) -> dict:
    _get_session_or_404(session_id)
    try:
        store.clear_mapping(session_id, account_code, actor=actor)
    except UnknownAccountError as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


# ------------------------------------------------------------------ accounts
@router.post("/sessions/{session_id}/accounts")
def add_account(session_id: str, body: AccountCreate) -> dict:
    _get_session_or_404(session_id)
    try:
        store.add_account(
            session_id, full_code=body.full_code, name=body.name,
            general_code=body.general_code, general_name=body.general_name,
            opening=body.opening, debit=body.debit, credit=body.credit,
            source_row=body.source_row, row_status=body.row_status,
            subsidiary_code=body.subsidiary_code, subsidiary_name=body.subsidiary_name,
            actor=body.actor,
        )
    except (EditingError, UnknownAccountError) as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


@router.put("/sessions/{session_id}/accounts/{account_code}")
def update_account(session_id: str, account_code: str, body: AccountUpdate) -> dict:
    _get_session_or_404(session_id)
    try:
        store.update_account(
            session_id, account_code, name=body.name,
            general_code=body.general_code, general_name=body.general_name,
            opening=body.opening, debit=body.debit, credit=body.credit,
            row_status=body.row_status, subsidiary_code=body.subsidiary_code,
            subsidiary_name=body.subsidiary_name, actor=body.actor,
        )
    except (EditingError, UnknownAccountError) as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


@router.post("/sessions/{session_id}/accounts/{account_code}/rename")
def rename_account(session_id: str, account_code: str, body: AccountRename) -> dict:
    _get_session_or_404(session_id)
    try:
        store.rename_account(session_id, account_code, body.new_code, actor=body.actor)
    except (EditingError, UnknownAccountError) as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


@router.delete("/sessions/{session_id}/accounts/{account_code}")
def delete_account(session_id: str, account_code: str, actor: str = Query(default="")) -> dict:
    _get_session_or_404(session_id)
    try:
        store.delete_account(session_id, account_code, actor=actor)
    except UnknownAccountError as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


# --------------------------------------------------------------------- notes
@router.post("/sessions/{session_id}/notes")
def add_note(session_id: str, body: NoteCreate) -> dict:
    _get_session_or_404(session_id)
    try:
        note = make_note(
            statement=body.statement, section=body.section, note_number=body.note_number,
            note_title=body.note_title, subnote_code=body.subnote_code,
            subnote_title=body.subnote_title,
        )
        store.add_note(session_id, note, actor=body.actor)
    except EditingError as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


@router.put("/sessions/{session_id}/notes")
def update_note(session_id: str, body: NoteUpdate) -> dict:
    _get_session_or_404(session_id)
    try:
        key = (body.statement.strip(), body.section.strip(),
               body.note_number.strip(), body.subnote_code.strip())
        note = make_note(
            statement=body.statement, section=body.section, note_number=body.note_number,
            note_title=body.note_title, subnote_code=body.subnote_code,
            subnote_title=body.subnote_title,
        )
        store.update_note(session_id, key, note, actor=body.actor)
    except EditingError as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


@router.delete("/sessions/{session_id}/notes")
def delete_note(
    session_id: str, statement: str = Query(...), section: str = Query(...),
    note_number: str = Query(...), subnote_code: str = Query(default=""),
    actor: str = Query(default=""),
) -> dict:
    _get_session_or_404(session_id)
    key = (statement.strip(), section.strip(), note_number.strip(), subnote_code.strip())
    try:
        store.delete_note(session_id, key, actor=actor)
    except EditingError as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


# ------------------------------------------------------------------- company
@router.put("/sessions/{session_id}/company")
def update_company(session_id: str, body: CompanyUpdate) -> dict:
    _get_session_or_404(session_id)
    try:
        company = make_company(
            code=body.code, name=body.name, fiscal_year=body.fiscal_year,
            currency=body.currency, unit=body.unit, prepared_by=body.prepared_by,
            status=body.status,
        )
        store.update_company(session_id, company, actor=body.actor)
    except EditingError as exc:
        raise _editing_http_error(exc) from exc
    return _session_payload(session_id)


# ------------------------------------------------------------------- exports
@router.get("/sessions/{session_id}/export.xlsx")
def export_session(session_id: str) -> StreamingResponse:
    session = _get_session_or_404(session_id)
    _, working, trail = store.snapshot(session_id)
    report = build_report(working, working.mappings)
    data = export_report_workbook(working, working.mappings, report, trail, session.source)
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "", working.company.code) or "session"
    filename = f"aram-pilot-{safe_code}-{working.company.fiscal_year}.xlsx"
    return StreamingResponse(
        BytesIO(data), media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/sessions/{session_id}/workspace.xlsx")
def export_workspace(session_id: str) -> StreamingResponse:
    _get_session_or_404(session_id)
    _, working, _ = store.snapshot(session_id)
    data = export_working_workbook(working)
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "", working.company.code) or "session"
    filename = f"aram-workspace-{safe_code}-{working.company.fiscal_year}.xlsx"
    return StreamingResponse(
        BytesIO(data), media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
