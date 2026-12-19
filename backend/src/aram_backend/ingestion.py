from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.models import FiscalYear, FiscalYearStatus, SourceDocument, SourceFile
from aram_backend.services.source_store import SourceStore

ALLOWED_SOURCE_SUFFIXES = frozenset({".csv", ".xlsx"})
ALLOWED_DOCUMENT_TYPES = frozenset(
    {"financial_statement", "general_ledger", "mapping", "trial_balance", "workspace_workbook", "pilot_workbook_v02"}
)


class SourceRegistrationError(ValueError):
    """Raised when source metadata cannot be registered safely."""


def register_source_document(
    session: Session,
    *,
    year_id: int,
    filename: str,
    document_type: str,
    content: bytes,
    store: SourceStore | None = None,
) -> SourceDocument:
    """Register immutable source metadata; optionally persist bytes (D-06).

    Re-registering the same bytes for the same fiscal year is idempotent. When a
    ``store`` is given, the bytes are written to the content-addressed store and
    referenced via ``SourceFile``; the SourceDocument row itself never holds the
    payload. The caller owns the transaction.
    """

    if not filename or "/" in filename or "\\" in filename:
        raise SourceRegistrationError("filename must not contain a path")
    safe_name = Path(filename).name
    if Path(safe_name).suffix.lower() not in ALLOWED_SOURCE_SUFFIXES:
        raise SourceRegistrationError("only .csv and .xlsx source files are supported")
    if document_type not in ALLOWED_DOCUMENT_TYPES:
        raise SourceRegistrationError("unsupported source document type")
    if not content:
        raise SourceRegistrationError("source file must not be empty")

    from aram_backend.services.workspace_sealing import refuse_sealed_source

    refuse_sealed_source(session, year_id)
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise SourceRegistrationError(f"fiscal year {year_id} does not exist")
    if year.status is not FiscalYearStatus.DRAFT:
        raise SourceRegistrationError(
            f"fiscal year {year_id} is {year.status.value.lower()} and cannot accept sources"
        )

    file_hash = hashlib.sha256(content).hexdigest()

    stored = None
    if store is not None:
        stored = store.put(content)
        if session.get(SourceFile, stored.sha256) is None:
            suffix = Path(safe_name).suffix.lower()
            content_type = (
                "text/csv"
                if suffix == ".csv"
                else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            session.add(
                SourceFile(
                    sha256=stored.sha256,
                    size=stored.size,
                    content_type=content_type,
                    stored_path=stored.stored_path,
                )
            )
            session.flush()

    existing = session.scalar(
        select(SourceDocument).where(
            SourceDocument.year_id == year_id,
            SourceDocument.file_hash == file_hash,
        )
    )
    if existing is not None:
        if existing.document_type != document_type and existing.filename != safe_name:
            raise SourceRegistrationError(
                "document type and filename mismatch for existing content hash"
            )
        if existing.document_type != document_type:
            raise SourceRegistrationError("document type mismatch for existing content hash")
        if existing.filename != safe_name:
            raise SourceRegistrationError("filename mismatch for existing content hash")
        if stored is not None and existing.source_file_hash is None:
            existing.source_file_hash = stored.sha256
            session.flush()
        return existing

    source = SourceDocument(
        year_id=year_id,
        filename=safe_name,
        file_hash=file_hash,
        document_type=document_type,
        source_file_hash=stored.sha256 if stored is not None else None,
    )
    session.add(source)
    session.flush()
    return source
