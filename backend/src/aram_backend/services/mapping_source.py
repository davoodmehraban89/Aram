"""Versioned intake for the original 1404 mapping workbook."""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.ingestion import SourceRegistrationError, register_source_document
from aram_backend.mapping_source_parser import (
    MappingSourceIssue,
    MappingSourceWorkbook,
    parse_mapping_source_1404,
)
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    MappingSourceEntry,
    MappingSourcePreview,
    MappingSourceReceipt,
    MappingSourceVersion,
    User,
    utc_now,
)
from aram_backend.services.audit import append_entry
from aram_backend.services.source_store import SourceStore


class MappingSourceError(ValueError):
    """Raised when an exact-file mapping preview cannot be confirmed safely."""


PREVIEW_TTL = timedelta(minutes=30)
MAX_MAPPING_SOURCE_BYTES = 20 * 1024 * 1024


def _safe_filename(filename: str) -> str:
    if not filename or "/" in filename or "\\" in filename:
        raise MappingSourceError("نام فایل معتبر نیست.")
    safe = Path(filename).name
    if Path(safe).suffix.lower() != ".xlsx" or len(safe) > 255:
        raise MappingSourceError("فایل نگاشت باید XLSX با نام معتبر باشد.")
    return safe


def _issue_dict(issue: MappingSourceIssue) -> dict[str, object]:
    return {
        "sheet": issue.sheet,
        "row": issue.row,
        "column": issue.column,
        "reason": issue.reason,
        "blocking": issue.blocking,
    }


def _preview_payload(
    parsed: MappingSourceWorkbook,
    *,
    preview_id: str,
    filename: str,
) -> dict[str, object]:
    keys = Counter(
        (
            row.account_code,
            row.entry_type,
            row.t1_code,
            row.t4_code,
            row.cap_class,
        )
        for row in parsed.rows
    )
    duplicate_groups = [
        {
            "key": list(key),
            "count": count,
            "source_rows": [
                row.source_row
                for row in parsed.rows
                if (
                    row.account_code,
                    row.entry_type,
                    row.t1_code,
                    row.t4_code,
                    row.cap_class,
                )
                == key
            ][:20],
        }
        for key, count in keys.items()
        if count > 1
    ]
    issues = [_issue_dict(issue) for issue in parsed.issues]
    return {
        "preview_id": preview_id,
        "filename": filename,
        "sheet_name": parsed.sheet_name,
        "file_sha256": parsed.source_sha256,
        "source_row_count": parsed.source_row_count,
        "source_column_count": parsed.source_column_count,
        "source_columns": list(parsed.source_columns),
        "formula_cell_count": parsed.formula_cell_count,
        "duplicate_key_group_count": len(duplicate_groups),
        "duplicate_key_groups": duplicate_groups[:50],
        "issues": issues,
        "can_confirm": not any(issue.blocking for issue in parsed.issues)
        and parsed.source_row_count > 0,
        "sample_rows": [
            {
                "source_row": row.source_row,
                "account_code": row.account_code,
                "entry_type": row.entry_type,
                "t1_code": row.t1_code,
                "t4_code": row.t4_code,
                "cap_class": row.cap_class,
                "note_number": row.note_number,
                "note_title": row.note_title,
                "subnote_title": row.subnote_title,
            }
            for row in parsed.rows[:20]
        ],
    }


def preview_mapping_source(
    session: Session,
    *,
    year_id: int,
    user: User,
    filename: str,
    content: bytes,
) -> dict[str, object]:
    safe_name = _safe_filename(filename)
    if not content or len(content) > MAX_MAPPING_SOURCE_BYTES:
        raise MappingSourceError("اندازه فایل نگاشت خالی یا بیش از حد مجاز است.")
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise MappingSourceError("دوره مالی پیدا نشد.")
    if year.status is not FiscalYearStatus.DRAFT:
        raise MappingSourceError("بارگذاری نگاشت فقط در دوره پیش‌نویس مجاز است.")

    parsed = parse_mapping_source_1404(content)
    preview_id = str(uuid4())
    payload = _preview_payload(parsed, preview_id=preview_id, filename=safe_name)
    preview = MappingSourcePreview(
        preview_id=preview_id,
        year_id=year_id,
        user_id=user.id,
        file_hash=parsed.source_sha256,
        filename=safe_name,
        preview_json=payload,
        expires_at=utc_now() + PREVIEW_TTL,
    )
    session.add(preview)
    session.flush()
    return payload


def _version_receipt(version: MappingSourceVersion, *, replayed: bool) -> dict[str, object]:
    return {
        "mapping_version_id": version.id,
        "version": version.version,
        "source_document_id": version.source_document_id,
        "file_sha256": version.file_hash,
        "filename": version.filename,
        "row_count": version.row_count,
        "column_count": version.column_count,
        "replayed": replayed,
    }


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        from datetime import UTC

        return value.replace(tzinfo=UTC)
    return value


def confirm_mapping_source(
    session: Session,
    *,
    year_id: int,
    user: User,
    preview_id: str,
    file_sha256: str,
    request_key: str,
    filename: str,
    content: bytes,
    store: SourceStore,
) -> dict[str, object]:
    safe_name = _safe_filename(filename)
    if not request_key or len(request_key) > 128:
        raise MappingSourceError("کلید درخواست معتبر نیست.")
    if not content or len(content) > MAX_MAPPING_SOURCE_BYTES:
        raise MappingSourceError("اندازه فایل نگاشت خالی یا بیش از حد مجاز است.")

    actual_hash = hashlib.sha256(content).hexdigest()
    if actual_hash != file_sha256:
        raise MappingSourceError("فایل پس از پیش‌نمایش تغییر کرده است؛ پیش‌نمایش تازه بسازید.")

    year = session.scalar(
        select(FiscalYear)
        .where(FiscalYear.id == year_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if year is None:
        raise MappingSourceError("دوره مالی پیدا نشد.")

    preview = session.scalar(
        select(MappingSourcePreview)
        .where(MappingSourcePreview.preview_id == preview_id)
        .with_for_update()
    )
    if (
        preview is None
        or preview.year_id != year_id
        or preview.user_id != user.id
        or preview.file_hash != actual_hash
        or preview.filename != safe_name
    ):
        raise MappingSourceError("پیش‌نمایش با فایل، کاربر یا دوره انتخاب‌شده مطابقت ندارد.")

    if preview.preview_json.get("can_confirm") is not True:
        raise MappingSourceError("پیش‌نمایش قابل تأیید نیست؛ فایل خالی یا دارای خطا است.")

    existing_receipt = session.scalar(
        select(MappingSourceReceipt).where(
            MappingSourceReceipt.year_id == year_id,
            MappingSourceReceipt.request_key == request_key,
        )
    )
    if existing_receipt is not None:
        if (
            existing_receipt.preview_id != preview_id
            or existing_receipt.file_hash != actual_hash
            or existing_receipt.user_id != user.id
        ):
            raise MappingSourceError("کلید درخواست قبلاً به پیش‌نمایش یا فایل دیگری متصل شده است.")
        existing_version = session.get(MappingSourceVersion, existing_receipt.mapping_version_id)
        if existing_version is None:
            raise MappingSourceError("رسید ثبت نگاشت به نسخه موجود متصل نیست.")
        return _version_receipt(existing_version, replayed=True)

    if year.status is not FiscalYearStatus.DRAFT:
        raise MappingSourceError("ثبت نگاشت فقط در دوره پیش‌نویس مجاز است.")

    if preview.confirmed_version_id is not None:
        confirmed = session.get(MappingSourceVersion, preview.confirmed_version_id)
        if confirmed is not None and confirmed.file_hash == actual_hash:
            session.add(
                MappingSourceReceipt(
                    year_id=year_id,
                    user_id=user.id,
                    preview_id=preview_id,
                    mapping_version_id=confirmed.id,
                    file_hash=actual_hash,
                    request_key=request_key,
                )
            )
            session.flush()
            return _version_receipt(confirmed, replayed=True)

    if _aware(preview.expires_at) <= utc_now():
        raise MappingSourceError("پیش‌نمایش منقضی شده است؛ دوباره پیش‌نمایش بگیرید.")

    existing_hash = session.scalar(
        select(MappingSourceVersion).where(
            MappingSourceVersion.year_id == year_id,
            MappingSourceVersion.file_hash == actual_hash,
        )
    )
    if existing_hash is not None:
        preview.confirmed_version_id = existing_hash.id
        session.add(
            MappingSourceReceipt(
                year_id=year_id,
                user_id=user.id,
                preview_id=preview_id,
                mapping_version_id=existing_hash.id,
                file_hash=actual_hash,
                request_key=request_key,
            )
        )
        session.flush()
        return _version_receipt(existing_hash, replayed=True)

    parsed = parse_mapping_source_1404(content)
    if any(issue.blocking for issue in parsed.issues) or not parsed.rows:
        raise MappingSourceError("خطاهای ردیفی باید پیش از تأیید اصلاح شوند.")

    try:
        source = register_source_document(
            session,
            year_id=year_id,
            filename=safe_name,
            document_type="mapping",
            content=content,
            store=store,
        )
    except SourceRegistrationError as exc:
        raise MappingSourceError(str(exc)) from exc

    latest_version = session.scalar(
        select(func.max(MappingSourceVersion.version)).where(
            MappingSourceVersion.year_id == year_id
        )
    )
    version_number = int(latest_version or 0) + 1
    version = MappingSourceVersion(
        year_id=year_id,
        source_document_id=source.id,
        file_hash=actual_hash,
        filename=safe_name,
        version=version_number,
        row_count=parsed.source_row_count,
        column_count=parsed.source_column_count,
        request_key=request_key,
        preview_id=preview_id,
        created_by=user.username,
    )
    session.add(version)
    session.flush()

    session.add_all(
        [
            MappingSourceEntry(
                year_id=year_id,
                mapping_version_id=version.id,
                source_row=row.source_row,
                account_code=row.account_code,
                t1_code=row.t1_code,
                cap_class=row.cap_class,
                t4_code=row.t4_code,
                t4_name=row.t4_name,
                entry_type=row.entry_type,
                note_raw=row.note_raw,
                note_number=row.note_number,
                note_title=row.note_title,
                subnote_title=row.subnote_title,
                formula_keys_json=list(row.formula_keys),
                raw_values_json=list(row.raw_values),
            )
            for row in parsed.rows
        ]
    )
    preview.confirmed_version_id = version.id
    session.add(
        MappingSourceReceipt(
            year_id=year_id,
            user_id=user.id,
            preview_id=preview_id,
            mapping_version_id=version.id,
            file_hash=actual_hash,
            request_key=request_key,
        )
    )
    append_entry(
        session,
        action="mapping_source.confirmed",
        actor=user.username,
        year_id=year_id,
        payload={
            "mapping_version_id": version.id,
            "version": version_number,
            "source_document_id": source.id,
            "file_sha256": actual_hash,
            "row_count": parsed.source_row_count,
        },
        retain_payload=True,
    )
    session.flush()
    return _version_receipt(version, replayed=False)


def list_mapping_source_versions(session: Session, *, year_id: int) -> list[dict[str, object]]:
    versions = session.scalars(
        select(MappingSourceVersion)
        .where(MappingSourceVersion.year_id == year_id)
        .order_by(MappingSourceVersion.version.desc())
    ).all()
    return [_version_receipt(version, replayed=False) for version in versions]
