"""HTTP API for the Pilot workbench (in-memory, audit-friendly, fail-closed)."""

from __future__ import annotations

import re
from io import BytesIO

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from aram_backend.pilot_demo import build_demo_workbook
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

router = APIRouter(prefix="/api/v1/pilot", tags=["pilot-workbench"])

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class MappingUpdate(BaseModel):
    statement: str = Field(min_length=1)
    section: str = Field(min_length=1)
    note_number: str = Field(min_length=1)
    subnote_code: str = ""
    approval_status: str = "Draft"
    reviewer: str = ""
    actor: str = ""


def _issues_payload(exc: PilotModelError) -> list[dict]:
    return [
        {
            "severity": issue.severity,
            "code": issue.code,
            "sheet": issue.sheet,
            "row": issue.row,
            "field": issue.field,
            "message": issue.message,
        }
        for issue in exc.issues
    ]


def _session_payload(session_id: str) -> dict:
    session, mappings, trail = store.snapshot(session_id)
    report = build_report(session.model, mappings)
    return {
        "session": {
            "id": session.id,
            "created_at": session.created_at,
            "source": session.source,
            "filename": session.filename,
        },
        "report": report,
        "accounts": accounts_table(session.model, mappings),
        "notes": notes_table(session.model),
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


def _get_session_or_404(session_id: str):
    try:
        return store.get(session_id)
    except UnknownSessionError as exc:
        raise HTTPException(404, detail={"message": "جلسه یافت نشد؛ دوباره فایل را وارد کنید."}) from exc


@router.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    _get_session_or_404(session_id)
    return _session_payload(session_id)


@router.put("/sessions/{session_id}/mappings/{account_code}")
def set_mapping(session_id: str, account_code: str, update: MappingUpdate) -> dict:
    _get_session_or_404(session_id)
    try:
        session = store.set_mapping(
            session_id,
            account_code,
            statement=update.statement.strip(),
            section=update.section.strip(),
            note_number=update.note_number.strip(),
            subnote_code=update.subnote_code.strip(),
            approval_status=update.approval_status,
            reviewer=update.reviewer,
            actor=update.actor,
        )
    except UnknownAccountError as exc:
        raise HTTPException(404, detail={"message": "حساب در این جلسه وجود ندارد."}) from exc
    except (UnknownTargetError, InvalidApprovalError) as exc:
        raise HTTPException(422, detail={"message": str(exc)}) from exc
    return _session_payload(session.id)


@router.delete("/sessions/{session_id}/mappings/{account_code}")
def clear_mapping(
    session_id: str, account_code: str, actor: str = Query(default="")
) -> dict:
    _get_session_or_404(session_id)
    try:
        session = store.clear_mapping(session_id, account_code, actor=actor)
    except UnknownAccountError as exc:
        raise HTTPException(404, detail={"message": "حساب در این جلسه وجود ندارد."}) from exc
    return _session_payload(session.id)


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    _get_session_or_404(session_id)
    store.delete(session_id)
    return {"deleted": session_id}


@router.get("/sessions/{session_id}/export.xlsx")
def export_session(session_id: str) -> StreamingResponse:
    _get_session_or_404(session_id)
    session, mappings, trail = store.snapshot(session_id)
    report = build_report(session.model, mappings)
    data = export_report_workbook(
        session.model, mappings, report, trail, session.source
    )
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "", session.model.company.code) or "session"
    filename = f"aram-pilot-{safe_code}-{session.model.company.fiscal_year}.xlsx"
    return StreamingResponse(
        BytesIO(data),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
