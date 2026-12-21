"""Safe intake and conversion for the original 1404 Source workbook."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.mapping_resolution import MappingCandidate, MappingResolver
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    LedgerSourcePreview,
    MappingSourceEntry,
    MappingSourceVersion,
    User,
)

from aram_backend.ledger_parser import LedgerRecord
from aram_backend.source_1404_rows import SourceRow, iter_source_rows


class LedgerSourceError(ValueError):
    """The source ledger cannot be safely previewed or imported."""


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

    def money(name: str, *, blank_zero: bool) -> Decimal | None:
        value = row.amounts[name]
        if value is None:
            return Decimal(0) if blank_zero else None
        return Decimal(value)

    return LedgerRecord(
        row_number=row.source_row,
        account_code=values[4] or "",
        general_code=values[7],
        account_name=values[10] or "",
        source_year=row.year,
        entry_type=values[5] or "",
        t1_code=values[11],
        t2_code=values[13],
        t3_code=values[15],
        t4_code=values[17],
        opening=money("OPENING", blank_zero=True) or Decimal(0),
        debit=money("Debit", blank_zero=True) or Decimal(0),
        credit=money("Credit", blank_zero=True) or Decimal(0),
        closing=money("CLOSING", blank_zero=True) or Decimal(0),
        statement_balance=money("مانده صورت مالی", blank_zero=False),
        source_note=values[0] or "",
        source_detail_note=values[2] or "",
        cap_class=values[3] or "",
        period_turnover=money("PERIODTURNOVER", blank_zero=False),
        source_columns=values,
        source_extensions=tuple(
            (cell.column, cell.value, cell.formula) for cell in row.extra_cells
        ),
    )


MAX_SOURCE_LEDGER_BYTES = 64 * 1024 * 1024
SOURCE_PARSER_VERSION = "1404-source-v1"
PREVIEW_TTL = timedelta(minutes=30)


def _safe_filename(filename: str) -> str:
    name = Path(filename or "").name.strip()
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
        account_code=row.values[4],
        entry_type=row.values[5],
        t1_code=row.values[11],
        t4_code=row.values[17],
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
    mapping_counts: Counter[str] = Counter()
    issue_rows: list[dict[str, object]] = []
    extension_samples: list[dict[str, object]] = []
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
            for cell in row.extra_cells:
                if len(extension_samples) < 100:
                    extension_samples.append(
                        {
                            "source_row": row.source_row,
                            "column": cell.column,
                            "value": cell.value,
                            "formula": cell.formula,
                        }
                    )
            if len(sample_rows) < 20:
                sample_rows.append(
                    {
                        "source_row": row.source_row,
                        "account_code": row.values[4],
                        "account_name": row.values[10],
                        "general_code": row.values[7],
                        "detail_codes": [
                            row.values[11], row.values[13], row.values[15], row.values[17]
                        ],
                        "detail_names": [
                            row.values[12], row.values[14], row.values[16], row.values[18]
                        ],
                        "cap_class": row.values[3],
                        "amounts": row.amounts,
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
        "issue_rows": issue_rows,
        "extension_samples": extension_samples,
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
            expires_at=datetime.now(timezone.utc) + PREVIEW_TTL,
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
