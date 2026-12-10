"""Authenticated retained DRAFT workbook IO; no financial runtime cutover."""

import json
from hmac import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from aram_backend.auth import current_user, require_launch
from aram_backend.config import get_settings
from aram_backend.database import get_session
from aram_backend.models import FiscalYear, User
from aram_backend.services.source_store import SourceStore, SourceStoreError
from aram_backend.services.workspace_import import WorkbookImportError
from aram_backend.services.workspace_io import (
    WorkbookExportLimit,
    confirm_selected_workbook,
    export_workbook,
    preview_authorization,
    preview_workbook,
)
from aram_backend.services.workspace_workbook import MAX_BYTES
from aram_backend.workspace_api import _engine, _writer

router = APIRouter(
    prefix="/api/v1/years/{year_id}/draft/workbook",
    tags=["draft-workbook"],
    dependencies=[Depends(require_launch)],
)
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _company(session: Session, year_id: int) -> int:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise HTTPException(404, "دوره یافت نشد.")
    return year.company_id


def _bytes(file: UploadFile) -> bytes:
    if (
        not file.filename
        or len(file.filename) > 512
        or "/" in file.filename
        or "\\" in file.filename
        or not file.filename.lower().endswith(".xlsx")
    ):
        raise HTTPException(422, "فایل با پسوند XLSX لازم است.")
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "حجم فایل بیش از حد مجاز است.")
    return content


@router.get("")
def download(
    year_id: int,
    kind: Literal["blank", "synthetic", "current"] = "current",
    include_ledger: bool = False,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> Response:
    company = _company(session, year_id)
    try:
        content = export_workbook(
            _engine(session),
            company_id=company,
            year_id=year_id,
            kind=kind,
            include_ledger=include_ledger,
        )
    except WorkbookExportLimit as exc:
        raise HTTPException(
            413, "حجم یا تعداد ردیف‌های دفتر بیش از حدود قالب است؛ خروجی ناقص ساخته نمی‌شود."
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            409,
            "خروجی ممکن نیست؛ پیش‌نویس تازه لازم است. نمونه مصنوعی فقط برای دوره خالی و دفتر کامل فقط با انتخاب صریح جایگزینی مجاز است.",
        ) from exc
    return Response(
        content,
        media_type=MIME,
        headers={
            "Content-Disposition": f'attachment; filename="workspace-{kind}-{year_id}.xlsx"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/preview")
def preview(
    year_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> JSONResponse:
    _writer(user)
    company = _company(session, year_id)
    content = _bytes(file)
    result = preview_workbook(
        _engine(session), company_id=company, year_id=year_id, content=content
    )
    if result["can_confirm"]:
        try:
            result["preview_id"] = preview_authorization(
                get_settings().source_store_root,
                actor=str(user.id),
                company=company,
                year=year_id,
                content=content,
            )
        except OSError as exc:
            raise HTTPException(503, "صدور شناسهٔ امن پیش‌نمایش ممکن نشد.") from exc
    status = (
        200
        if result["can_confirm"]
        else 409
        if any(e["code"] == "scope_or_freshness" for e in result["errors"])
        else 422
    )
    return JSONResponse(result, status_code=status)


@router.post("/confirm")
def confirm(
    year_id: int,
    file: UploadFile = File(...),
    preview_id: str = Form(..., pattern=r"^[a-f0-9]{64}$"),
    expected_sha256: str = Form(..., pattern=r"^[a-f0-9]{64}$"),
    request_key: str = Form(..., min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$"),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _writer(user)
    company = _company(session, year_id)
    content = _bytes(file)
    try:
        authorized = preview_authorization(
            get_settings().source_store_root,
            actor=str(user.id),
            company=company,
            year=year_id,
            content=content,
        )
        if not compare_digest(preview_id, authorized):
            raise HTTPException(409, "شناسهٔ پیش‌نمایش برای این کاربر، دوره یا فایل معتبر نیست.")
    except OSError as exc:
        raise HTTPException(503, "بررسی شناسهٔ امن پیش‌نمایش ممکن نشد.") from exc
    try:
        receipt = confirm_selected_workbook(
            _engine(session),
            company_id=company,
            year_id=year_id,
            content=content,
            expected_sha256=expected_sha256,
            actor=str(user.id),
            request_key=request_key,
            store=SourceStore(get_settings().source_store_root),
            filename=file.filename,
        )
    except SourceStoreError as exc:
        raise HTTPException(
            503, "ذخیره امن فایل ممکن نشد؛ پس از رفع مشکل با همان کلید دوباره تلاش کنید."
        ) from exc
    except WorkbookImportError as exc:
        if str(exc).startswith("workbook errors: "):
            raise HTTPException(
                422,
                {
                    "message_fa": "فایل خطا دارد؛ پیش‌نمایش تازه بگیرید.",
                    "diagnostics": json.loads(str(exc).removeprefix("workbook errors: ")),
                },
            ) from exc
        raise HTTPException(
            409,
            "فایل یا درخواست تغییر کرده است؛ پیش‌نمایش تازه بگیرید یا تلاش قبلی را با همان فایل و کلید تکرار کنید.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            409, "نسخه یا منبع دوره تغییر کرده است؛ فایل را دوباره دریافت و بررسی کنید."
        ) from exc
    return dict(
        revision=receipt["revision"],
        digest=receipt["digest"],
        sha256=expected_sha256,
        retained_draft_only=True,
    )
