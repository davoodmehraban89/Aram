"""Safe intake and conversion for the original 1404 Source workbook."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from aram_backend.domain.mapping_resolution import (
    MappingCandidate,
    MappingResolution,
    MappingResolver,
)
from aram_backend.domain.normalization import normalize_fa
from aram_backend.ingestion import register_source_document
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    LedgerBalance,
    LedgerSourcePreview,
    LedgerSourceReceipt,
    LedgerSourceVersion,
    MappingSourceEntry,
    MappingSourceVersion,
    User,
)
from aram_backend.services.audit import append_entry
from aram_backend.services.source_store import SourceStore
from aram_backend.source_1404_rows import SourceRow, iter_source_rows


class LedgerSourceError(ValueError):
    """The source ledger cannot be safely previewed or imported."""


class LedgerSourceConflict(LedgerSourceError):
    """A stale preview or idempotency key conflicts with an existing import."""


def source_row_to_ledger_record(row: SourceRow) -> LedgerRecord:
    """Convert one validated 1404 physical Source row without dropping columns."""
    if row.year != 1404:
        raise LedgerSourceError(
            f"Source row {row.source_row}: comparative or invalid year is not importable"
        )
    if row.issues:
        details = ", ".join(f"{issue.column}: {issue.reason}" for issue in row.issues)
        raise LedgerSourceError(f"Source row {row.source_row}: {details}")

    values = row.values

    def money(name: str) -> Decimal | None:
        value = row.amounts[name]
        return Decimal(value) if value is not None else None

    def required_money(name: str) -> Decimal:
        value = row.amounts[name]
        if value is None:
            raise LedgerSourceError(
                f"Source row {row.source_row}: required amount {name} is blank; zero is not inferred"
            )
        return Decimal(value)

    return LedgerRecord(
        row_number=row.source_row,
        account_code=row.code(4) or "",
        general_code=row.code(7),
        account_name=values[10] or "",
        source_year=row.year,
        entry_type=values[5] or "",
        t1_code=row.code(11),
        t2_code=row.code(13),
        t3_code=row.code(15),
        t4_code=row.code(17),
        opening=required_money("OPENING"),
        debit=required_money("Debit"),
        credit=required_money("Credit"),
        closing=required_money("CLOSING"),
        statement_balance=money("مانده صورت مالی"),
        source_note=values[0] or "",
        source_detail_note=values[2] or "",
        cap_class=values[3] or "",
        period_turnover=money("PERIODTURNOVER"),
        source_columns=values,
        source_formulas=tuple(
            (
                cell.column,
                cell.formula,
                cell.cached_value,
                cell.formula_type,
                cell.shared_index,
                cell.reference,
            )
            for cell in row.formula_cells
        ),
        source_extensions=tuple(
            (cell.column, cell.value, cell.formula) for cell in row.extra_cells
        ),
    )


MAX_SOURCE_LEDGER_BYTES = 64 * 1024 * 1024
SOURCE_PARSER_VERSION = "1404-source-v4"
PREVIEW_TTL = timedelta(minutes=30)


def _safe_filename(filename: str) -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or Path(name).suffix.lower() != ".xlsx" or len(name) > 512:
        raise LedgerSourceError("فایل دفتر باید یک فایل XLSX معتبر باشد.")
    return name


def _resolver_for_version(
    session: Session, *, year_id: int, mapping_version_id: int
) -> tuple[MappingSourceVersion, MappingResolver]:
    version = session.scalar(
        select(MappingSourceVersion).where(
            MappingSourceVersion.id == mapping_version_id,
            MappingSourceVersion.year_id == year_id,
        )
    )
    if version is None:
        raise LedgerSourceError("نسخه نگاشت انتخاب‌شده متعلق به این دوره مالی نیست.")
    entries = session.scalars(
        select(MappingSourceEntry)
        .where(
            MappingSourceEntry.year_id == year_id,
            MappingSourceEntry.mapping_version_id == mapping_version_id,
        )
        .order_by(MappingSourceEntry.source_row)
    ).all()
    if not entries:
        raise LedgerSourceError("نسخه نگاشت انتخاب‌شده فاقد ردیف قابل استفاده است.")
    candidates = [
        MappingCandidate(
            id=entry.id,
            source_row=entry.source_row,
            account_code=entry.account_code,
            entry_type=entry.entry_type,
            t1_code=entry.t1_code or None,
            t4_code=entry.t4_code or None,
            cap_class=entry.cap_class or None,
            note_number=entry.note_number or None,
            note_title=entry.note_title or None,
            subnote_title=entry.subnote_title or None,
        )
        for entry in entries
    ]
    return version, MappingResolver(candidates)


def _mapping_sample(row: SourceRow, resolver: MappingResolver) -> dict[str, object]:
    result = resolver.resolve(
        account_code=row.code(4),
        entry_type=row.values[5],
        t1_code=row.code(11),
        t4_code=row.code(17),
        cap_class=row.values[3],
    )
    entry = result.entry
    return {
        "status": result.status.value,
        "candidate_ids": list(result.candidate_ids),
        "candidate_source_rows": list(result.candidate_source_rows),
        "note_number": entry.note_number if entry is not None else None,
        "note_title": entry.note_title if entry is not None else None,
        "subnote_title": entry.subnote_title if entry is not None else None,
    }


def preview_source_ledger(
    session: Session,
    *,
    year_id: int,
    user: User,
    filename: str,
    content: bytes,
    mapping_version_id: int,
) -> dict[str, object]:
    """Create an actor/year/file/mapping-bound preview without importing rows."""
    if not content or len(content) > MAX_SOURCE_LEDGER_BYTES:
        raise LedgerSourceError("اندازه فایل دفتر خالی یا بیش از حد مجاز است.")
    safe_name = _safe_filename(filename)
    year = session.scalar(select(FiscalYear).where(FiscalYear.id == year_id))
    if year is None:
        raise LedgerSourceError("دوره مالی پیدا نشد.")
    if year.year != 1404:
        raise LedgerSourceError("این مسیر ورود فقط برای ساختار سال ۱۴۰۴ فعال است.")
    if year.status is not FiscalYearStatus.DRAFT:
        raise LedgerSourceError("پیش‌نمایش ورود دفتر فقط در دوره پیش‌نویس مجاز است.")

    mapping_version, resolver = _resolver_for_version(
        session, year_id=year_id, mapping_version_id=mapping_version_id
    )
    file_hash = sha256(content).hexdigest()
    target_rows = 0
    importable_rows = 0
    skipped_rows = 0
    comparative_rows = 0
    comparative_skipped_rows = 0
    invalid_year_rows = 0
    extension_cell_count = 0
    formula_cell_count = 0
    mapping_counts: Counter[str] = Counter()
    issue_rows: list[dict[str, object]] = []
    extension_samples: list[dict[str, object]] = []
    formula_samples: list[dict[str, object]] = []
    sample_rows: list[dict[str, object]] = []

    for row in iter_source_rows(content, current_year=1404):
        if row.year == 1404:
            target_rows += 1
            if row.issues:
                skipped_rows += 1
                if len(issue_rows) < 100:
                    issue_rows.append(
                        {
                            "source_row": row.source_row,
                            "issues": [
                                {"column": issue.column, "reason": issue.reason}
                                for issue in row.issues
                            ],
                        }
                    )
                continue
            importable_rows += 1
            mapping = _mapping_sample(row, resolver)
            mapping_counts[str(mapping["status"])] += 1
            extension_cell_count += len(row.extra_cells)
            formula_cell_count += len(row.formula_cells)
            for formula_cell in row.formula_cells:
                if len(formula_samples) < 100:
                    formula_samples.append(
                        {
                            "source_row": row.source_row,
                            "column": formula_cell.column,
                            "formula": formula_cell.formula,
                            "cached_value": formula_cell.cached_value,
                            "formula_type": formula_cell.formula_type,
                            "shared_index": formula_cell.shared_index,
                            "reference": formula_cell.reference,
                        }
                    )
            for extra_cell in row.extra_cells:
                if len(extension_samples) < 100:
                    extension_samples.append(
                        {
                            "source_row": row.source_row,
                            "column": extra_cell.column,
                            "value": extra_cell.value,
                            "formula": extra_cell.formula,
                        }
                    )
            if len(sample_rows) < 20:
                sample_rows.append(
                    {
                        "source_row": row.source_row,
                        "account_code": row.code(4),
                        "account_name": row.values[10],
                        "general_code": row.code(7),
                        "detail_codes": [
                            row.code(11),
                            row.code(13),
                            row.code(15),
                            row.code(17),
                        ],
                        "detail_names": [
                            row.values[12],
                            row.values[14],
                            row.values[16],
                            row.values[18],
                        ],
                        "cap_class": row.values[3],
                        "amounts": {
                            key: str(value) if value is not None else None
                            for key, value in row.amounts.items()
                        },
                        "mapping": mapping,
                    }
                )
        elif row.year == 1403:
            comparative_rows += 1
            if row.issues:
                comparative_skipped_rows += 1
        else:
            invalid_year_rows += 1

    counts = {
        "matched": mapping_counts["matched"],
        "incomplete": mapping_counts["incomplete"],
        "unmatched": mapping_counts["unmatched"],
        "ambiguous": mapping_counts["ambiguous"],
    }
    requires_acknowledgement = bool(
        skipped_rows
        or comparative_rows
        or extension_cell_count
        or formula_cell_count
        or counts["incomplete"]
        or counts["unmatched"]
        or counts["ambiguous"]
    )
    can_confirm = importable_rows > 0 and invalid_year_rows == 0
    fingerprint_payload = {
        "parser_version": SOURCE_PARSER_VERSION,
        "file_sha256": file_hash,
        "mapping_version_id": mapping_version_id,
        "target_row_count": target_rows,
        "importable_row_count": importable_rows,
        "skipped_row_count": skipped_rows,
        "comparative_row_count": comparative_rows,
        "comparative_skipped_row_count": comparative_skipped_rows,
        "invalid_year_row_count": invalid_year_rows,
        "mapping_counts": counts,
        "extension_cell_count": extension_cell_count,
        "formula_cell_count": formula_cell_count,
        "issue_rows": issue_rows,
        "extension_samples": extension_samples,
        "formula_samples": formula_samples,
    }
    fingerprint = sha256(
        json.dumps(
            fingerprint_payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    preview_id = str(uuid4())
    preview_json: dict[str, object] = {
        **fingerprint_payload,
        "fingerprint": fingerprint,
        "sample_rows": sample_rows,
        "requires_acknowledgement": requires_acknowledgement,
        "can_confirm": can_confirm,
    }
    session.add(
        LedgerSourcePreview(
            preview_id=preview_id,
            year_id=year_id,
            user_id=user.id,
            mapping_version_id=mapping_version_id,
            file_hash=file_hash,
            filename=safe_name,
            preview_json=preview_json,
            expires_at=datetime.now(UTC) + PREVIEW_TTL,
        )
    )
    session.flush()
    return {
        "preview_id": preview_id,
        "file_sha256": file_hash,
        "filename": safe_name,
        "mapping_version_id": mapping_version_id,
        "mapping_version": mapping_version.version,
        **preview_json,
    }


class _CountingMappingResolver(MappingResolver):
    def __init__(self, resolver: MappingResolver) -> None:
        self._resolver = resolver
        self.counts: Counter[str] = Counter()

    def resolve(
        self,
        *,
        account_code: str | None,
        entry_type: str | None,
        t1_code: str | None,
        t4_code: str | None,
        cap_class: str | None,
    ) -> MappingResolution:
        result = self._resolver.resolve(
            account_code=account_code,
            entry_type=entry_type,
            t1_code=t1_code,
            t4_code=t4_code,
            cap_class=cap_class,
        )
        self.counts[result.status.value] += 1
        return result


def _version_summary(version: LedgerSourceVersion) -> dict[str, object]:
    return {
        "ledger_source_version_id": version.id,
        "version": version.version,
        "source_document_id": version.source_document_id,
        "mapping_version_id": version.mapping_version_id,
        "created_by": version.created_by,
        "created_at": version.created_at.isoformat() if version.created_at else None,
        "file_sha256": version.file_hash,
        "filename": version.filename,
        "row_count": version.row_count,
        "comparative_row_count": version.comparative_row_count,
        "skipped_row_count": version.skipped_row_count,
        "mapping_counts": {
            "matched": version.matched_count,
            "incomplete": version.incomplete_count,
            "unmatched": version.unmatched_count,
            "ambiguous": version.ambiguous_count,
        },
        "extension_cell_count": version.extension_cell_count,
        "formula_cell_count": version.formula_cell_count,
    }


def confirm_source_ledger(
    session: Session,
    *,
    year_id: int,
    user: User,
    filename: str,
    content: bytes,
    preview_id: str,
    file_sha256: str,
    mapping_version_id: int,
    request_key: str,
    acknowledge_warnings: bool,
    store: SourceStore,
) -> dict[str, object]:
    """Atomically register the original file, immutable version, receipt and 1404 rows."""
    if not request_key or len(request_key) > 128:
        raise LedgerSourceError("کلید درخواست تأیید نامعتبر است.")
    if not content or len(content) > MAX_SOURCE_LEDGER_BYTES:
        raise LedgerSourceError("اندازه فایل دفتر خالی یا بیش از حد مجاز است.")
    safe_name = _safe_filename(filename)
    actual_hash = sha256(content).hexdigest()
    if actual_hash != file_sha256:
        raise LedgerSourceConflict("محتوای فایل با پیش‌نمایش تأییدشده یکسان نیست.")

    # SQLite SELECT FOR UPDATE is a no-op. Obtain write intent on the existing
    # writer/sealer barrier before reading replay state, even on an exact retry.
    # This works in the caller's transaction, including when it already wrote.
    if session.get_bind().dialect.name == "sqlite":
        generation = session.execute(
            text(
                "UPDATE workspace_writer_barrier SET generation = generation + 1 "
                "WHERE id = 1 RETURNING generation"
            )
        ).scalar_one_or_none()
        if generation is None:
            raise LedgerSourceConflict("مانع هم‌زمانی ثبت دفتر در دسترس نیست.")
    # PostgreSQL locks the fiscal year; both dialects now serialize before replay.
    year = session.scalar(
        select(FiscalYear)
        .where(FiscalYear.id == year_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if year is None or year.year != 1404:
        raise LedgerSourceError("دوره مالی مقصد معتبر نیست.")

    existing = session.scalar(
        select(LedgerSourceReceipt).where(
            LedgerSourceReceipt.year_id == year_id,
            LedgerSourceReceipt.request_key == request_key,
        )
    )
    if existing is not None:
        if (
            existing.user_id != user.id
            or existing.preview_id != preview_id
            or existing.file_hash != actual_hash
        ):
            raise LedgerSourceConflict(
                "کلید درخواست قبلاً برای فایل یا پیش‌نمایش دیگری مصرف شده است."
            )
        version = session.get(LedgerSourceVersion, existing.ledger_source_version_id)
        if version is None:
            raise LedgerSourceConflict("رسید قبلی به نسخه دفتر موجود متصل نیست.")
        if version.mapping_version_id != mapping_version_id or version.filename != safe_name:
            raise LedgerSourceConflict("نسخه نگاشت یا نام فایل با رسید قبلی یکسان نیست.")
        return {**_version_summary(version), "receipt_id": existing.id, "replayed": True}

    if year.status is not FiscalYearStatus.DRAFT:
        raise LedgerSourceConflict("ثبت دفتر فقط در دوره پیش‌نویس مجاز است.")

    preview = session.scalar(
        select(LedgerSourcePreview)
        .where(
            LedgerSourcePreview.preview_id == preview_id,
            LedgerSourcePreview.year_id == year_id,
        )
        .with_for_update()
    )
    if preview is None:
        raise LedgerSourceError("پیش‌نمایش دفتر پیدا نشد یا متعلق به این دوره نیست.")
    if (
        preview.user_id != user.id
        or preview.file_hash != actual_hash
        or preview.filename != safe_name
        or preview.mapping_version_id != mapping_version_id
    ):
        raise LedgerSourceConflict("پیش‌نمایش به کاربر، فایل یا نسخه نگاشت دیگری تعلق دارد.")
    if preview.confirmed_version_id is not None:
        raise LedgerSourceConflict("این پیش‌نمایش قبلاً تأیید شده است.")
    expires_at = preview.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        raise LedgerSourceConflict("مهلت پیش‌نمایش پایان یافته است.")
    preview_data = preview.preview_json
    if preview_data.get("parser_version") != SOURCE_PARSER_VERSION:
        raise LedgerSourceConflict("نسخه تحلیل فایل تغییر کرده است؛ پیش‌نمایش تازه بگیرید.")
    if preview_data.get("can_confirm") is not True:
        raise LedgerSourceError("این فایل با خطای ساختاری یا دوره مالی نامعتبر قابل تأیید نیست.")
    if preview_data.get("requires_acknowledgement") and not acknowledge_warnings:
        raise LedgerSourceError("برای ثبت فایل، هشدارها و ردیف‌های خارج از دوره را تأیید کنید.")

    _, resolver = _resolver_for_version(
        session, year_id=year_id, mapping_version_id=mapping_version_id
    )

    source_document = register_source_document(
        session,
        year_id=year_id,
        filename=safe_name,
        document_type="general_ledger",
        content=content,
        store=store,
    )
    latest_ledger_import = (
        session.scalar(
            select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
        )
        or 0
    )
    latest_source_version = (
        session.scalar(
            select(func.max(LedgerSourceVersion.version)).where(
                LedgerSourceVersion.year_id == year_id
            )
        )
        or 0
    )
    version_number = max(latest_ledger_import, latest_source_version) + 1
    mapping_counts = preview_data["mapping_counts"]
    version = LedgerSourceVersion(
        year_id=year_id,
        source_document_id=source_document.id,
        mapping_version_id=mapping_version_id,
        file_hash=actual_hash,
        filename=safe_name,
        version=version_number,
        row_count=int(preview_data["importable_row_count"]),
        comparative_row_count=int(preview_data["comparative_row_count"]),
        skipped_row_count=int(preview_data["skipped_row_count"]),
        matched_count=int(mapping_counts["matched"]),
        incomplete_count=int(mapping_counts["incomplete"]),
        unmatched_count=int(mapping_counts["unmatched"]),
        ambiguous_count=int(mapping_counts["ambiguous"]),
        extension_cell_count=int(preview_data["extension_cell_count"]),
        formula_cell_count=int(preview_data["formula_cell_count"]),
        created_by=user.username,
    )
    session.add(version)
    session.flush()
    receipt = LedgerSourceReceipt(
        year_id=year_id,
        user_id=user.id,
        preview_id=preview_id,
        ledger_source_version_id=version.id,
        file_hash=actual_hash,
        request_key=request_key,
    )
    session.add(receipt)
    preview.confirmed_version_id = version.id

    counting_resolver = _CountingMappingResolver(resolver)
    stats: Counter[str] = Counter()

    def records() -> Iterator[LedgerRecord]:
        for row in iter_source_rows(content, current_year=1404):
            if row.year == 1404:
                stats["target_row_count"] += 1
                if row.issues:
                    stats["skipped_row_count"] += 1
                    continue
                stats["importable_row_count"] += 1
                stats["extension_cell_count"] += len(row.extra_cells)
                stats["formula_cell_count"] += len(row.formula_cells)
                yield source_row_to_ledger_record(row)
            elif row.year == 1403:
                stats["comparative_row_count"] += 1
                if row.issues:
                    stats["comparative_skipped_row_count"] += 1
            else:
                stats["invalid_year_row_count"] += 1

    from aram_backend.services.ledger_import import import_ledger_balances

    imported = import_ledger_balances(
        session,
        year_id=year_id,
        source_document_id=source_document.id,
        records=records(),
        source_sheet="Source",
        import_version=version_number,
        ledger_source_version_id=version.id,
        mapping_resolver=counting_resolver,
    )
    expected_keys = (
        "target_row_count",
        "importable_row_count",
        "skipped_row_count",
        "comparative_row_count",
        "comparative_skipped_row_count",
        "invalid_year_row_count",
        "extension_cell_count",
        "formula_cell_count",
    )
    if imported != int(preview_data["importable_row_count"]) or any(
        stats[key] != int(preview_data[key]) for key in expected_keys
    ):
        raise LedgerSourceConflict("شمار ردیف‌ها هنگام تأیید با پیش‌نمایش یکسان نیست.")
    actual_mapping_counts = {
        key: counting_resolver.counts[key]
        for key in ("matched", "incomplete", "unmatched", "ambiguous")
    }
    if actual_mapping_counts != mapping_counts:
        raise LedgerSourceConflict("نتیجه تطبیق نگاشت هنگام تأیید با پیش‌نمایش یکسان نیست.")
    session.flush()
    append_entry(
        session,
        action="ledger_source.confirmed",
        actor=user.username,
        year_id=year_id,
        payload={
            "ledger_source_version_id": version.id,
            "version": version_number,
            "source_document_id": source_document.id,
            "file_sha256": actual_hash,
            "mapping_version_id": mapping_version_id,
            "preview_id": preview_id,
            "request_key": request_key,
            "row_count": imported,
            "comparative_row_count": stats["comparative_row_count"],
            "skipped_row_count": stats["skipped_row_count"],
            "mapping_counts": actual_mapping_counts,
        },
        retain_payload=True,
    )
    return {
        **_version_summary(version),
        "receipt_id": receipt.id,
        "replayed": False,
    }


def list_ledger_source_versions(session: Session, *, year_id: int) -> list[dict[str, object]]:
    versions = session.scalars(
        select(LedgerSourceVersion)
        .where(LedgerSourceVersion.year_id == year_id)
        .order_by(LedgerSourceVersion.version.desc())
    ).all()
    return [_version_summary(version) for version in versions]


def list_ledger_source_rows(
    session: Session,
    *,
    year_id: int,
    version_id: int,
    offset: int,
    limit: int,
    account: str = "",
    status: str = "",
) -> dict[str, object]:
    """Read a bounded page of one immutable import, with every candidate destination."""
    version = session.scalar(
        select(LedgerSourceVersion).where(
            LedgerSourceVersion.id == version_id, LedgerSourceVersion.year_id == year_id
        )
    )
    if version is None:
        raise LedgerSourceError("نسخه دفتر متعلق به این دوره نیست.")
    if offset < 0 or not 1 <= limit <= 200:
        raise LedgerSourceError("محدوده نمایش ردیف‌ها معتبر نیست.")
    if status not in {"", "matched", "incomplete", "unmatched", "ambiguous"}:
        raise LedgerSourceError("وضعیت نگاشت نامعتبر است.")
    filters: list[ColumnElement[bool]] = [
        LedgerBalance.year_id == year_id,
        LedgerBalance.ledger_source_version_id == version_id,
    ]
    code = normalize_fa(account)
    if code:
        filters.append(
            or_(LedgerBalance.subsidiary_code == code, LedgerBalance.account_full_code == code)
        )
    if status:
        filters.append(LedgerBalance.mapping_status == status)
    total = session.scalar(select(func.count()).select_from(LedgerBalance).where(*filters))
    rows = session.scalars(
        select(LedgerBalance)
        .where(*filters)
        .order_by(LedgerBalance.source_row)
        .offset(offset)
        .limit(limit)
    ).all()
    ids = {candidate for row in rows for candidate in row.mapping_candidate_entry_ids_json}
    candidates = {
        entry.id: entry
        for entry in session.scalars(
            select(MappingSourceEntry).where(
                MappingSourceEntry.year_id == year_id,
                MappingSourceEntry.mapping_version_id == version.mapping_version_id,
                MappingSourceEntry.id.in_(ids),
            )
        )
    }
    return {
        "version_id": version.id,
        "mapping_version_id": version.mapping_version_id,
        "source_document_id": version.source_document_id,
        "filename": version.filename,
        "file_sha256": version.file_hash,
        "total": int(total or 0),
        "offset": offset,
        "limit": limit,
        "rows": [
            {
                "id": row.id,
                "source_row": row.source_row,
                "source_sheet": row.source_sheet,
                "account_code": row.subsidiary_code,
                "account_full_code": row.account_full_code,
                "account_name": row.account_name,
                "detail_codes": [
                    row.detail1_code,
                    row.detail2_code,
                    row.detail3_code,
                    row.detail4_code,
                ],
                "detail5_code": row.detail5_code,
                "detail5_name": row.detail5_name,
                "entry_type": row.entry_type,
                "source_note": row.source_note,
                "source_detail_note": row.source_detail_note,
                "opening": str(row.opening),
                "debit": str(row.debit),
                "credit": str(row.credit),
                "closing": str(row.closing),
                "statement_balance": (
                    str(row.statement_balance) if row.statement_balance is not None else None
                ),
                "period_turnover": (
                    str(row.period_turnover) if row.period_turnover is not None else None
                ),
                "source_values": row.source_columns_json,
                "source_formulas": row.source_formulas_json,
                "source_extensions": row.source_extensions_json,
                "mapping_status": row.mapping_status,
                "mapping_source_entry_id": row.mapping_source_entry_id,
                "candidates": [
                    {
                        "id": candidates[identifier].id,
                        "source_row": candidates[identifier].source_row,
                        "note_number": candidates[identifier].note_number,
                        "note_title": candidates[identifier].note_title,
                        "subnote_title": candidates[identifier].subnote_title,
                    }
                    for identifier in row.mapping_candidate_entry_ids_json
                    if identifier in candidates
                ],
            }
            for row in rows
        ],
    }
