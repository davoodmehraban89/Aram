from __future__ import annotations

import enum
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    event,
    inspect,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from aram_backend.database import Base
from aram_backend.domain.money import Rial


def utc_now() -> datetime:
    return datetime.now(UTC)


class ProtectedYearError(ValueError):
    """A persisted approved/locked year rejects an input mutation."""


class ExactRialInt64(TypeDecorator[int]):
    """Signed int64 semantics with pre-coercion PostgreSQL validation.

    SQLite keeps INTEGER affinity for exact integer storage. PostgreSQL uses
    unconstrained NUMERIC so BEFORE INSERT guards can still see and reject a
    fractional input before any BIGINT rounding; results are normalized to int.
    """

    impl = BigInteger
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Numeric())
        return dialect.type_descriptor(BigInteger())

    def process_result_value(self, value: Any, dialect: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, Decimal):
            if value != value.to_integral_value():
                raise ValueError("stored rial amount is not an integer")
            return int(value)
        if isinstance(value, float) and not value.is_integer():
            raise ValueError("stored rial amount is not an integer")
        return int(value)


class FiscalYearStatus(enum.StrEnum):
    DRAFT = "Draft"
    APPROVED = "Approved"
    LOCKED = "Locked"


class StatementType(enum.StrEnum):
    BALANCE_SHEET = "BS"
    INCOME_STATEMENT = "IS"
    CASH_FLOW = "CF"
    EQUITY = "EQ"


class UserRole(enum.StrEnum):
    """Local application roles (Phase 7, offline desktop; no runtime network).

    admin: manage users, approve reopen requests, lock years, backup.
    reviewer: approve years and reopen requests.
    preparer: import, map, build statements, request reopen.
    """

    ADMIN = "admin"
    REVIEWER = "reviewer"
    PREPARER = "preparer"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    fiscal_years: Mapped[list[FiscalYear]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class FiscalYear(TimestampMixin, Base):
    __tablename__ = "fiscal_years"
    __table_args__ = (
        UniqueConstraint("company_id", "year", name="uq_fiscal_year_company_year"),
        CheckConstraint("year > 0", name="positive_year"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    year: Mapped[int] = mapped_column(Integer)
    status: Mapped[FiscalYearStatus] = mapped_column(
        Enum(FiscalYearStatus, native_enum=False), default=FiscalYearStatus.DRAFT
    )
    company: Mapped[Company] = relationship(back_populates="fiscal_years")


class YearOwnedMixin:
    year_id: Mapped[int] = mapped_column(
        ForeignKey("fiscal_years.id", ondelete="RESTRICT"), index=True
    )


class ReopenRequest(TimestampMixin, YearOwnedMixin, Base):
    """A controlled request to reopen a LOCKED year (D-07, booklet §7).

    LOCKED -> APPROVED is permitted only when an ``approved`` request exists.
    Reopening versions the output; it never edits locked rows in place.
    """

    __tablename__ = "reopen_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    reason: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[str] = mapped_column(String(128), default="")
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")


class ManualInput(TimestampMixin, YearOwnedMixin, Base):
    """A documented manual input with two-person approval (B1-09/F1-03; ADR-043).

    Owner/analyst figures absent from every ledger (gas volumes, category splits,
    cost-nature allocations, tax paid, restatement deltas, narratives) enter the
    product only through this table — never an estimate (§8 rules 11/13). A maker
    (preparer) creates a ``pending`` input citing reason + evidence; a *different*
    checker (reviewer) approves it. Exactly one of ``value_mr`` (signed million
    rial) or ``value_text`` (narrative) is set. Re-submission after rejection adds
    a new ``version``; approved inputs are immutable in place. The engines read
    only ``approved`` inputs.
    """

    __tablename__ = "manual_inputs"
    __table_args__ = (
        UniqueConstraint("year_id", "key", "version", name="uq_manual_input_year_key_version"),
        CheckConstraint("version > 0", name="positive_manual_input_version"),
        CheckConstraint(
            "(value_mr IS NULL) <> (value_text IS NULL)", name="manual_input_exactly_one_value"
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="manual_input_status_valid"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(128), index=True)
    value_mr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_by: Mapped[str] = mapped_column(String(128), default="")
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    # Q2: official-workbook fixtures are TEST/DEMO only; real-mode year approval
    # rejects them (services/manual_input.assert_no_fixture_inputs).
    provenance: Mapped[str] = mapped_column(String(32), default="owner_document")


class AuditEntry(Base):
    """Append-only, hash-chained audit log (D-07, booklet §12).

    chain_hash = SHA256(previous_hash || payload_hash). UPDATE/DELETE are blocked
    by triggers; verify_chain detects any tampering with past entries.
    """

    __tablename__ = "audit_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    year_id: Mapped[int | None] = mapped_column(
        ForeignKey("fiscal_years.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    actor: Mapped[str] = mapped_column(String(128), default="")
    action: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    previous_hash: Mapped[str] = mapped_column(String(64))
    chain_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class User(TimestampMixin, Base):
    """Local application user with a role (Phase 7, booklet §7/§12).

    Passwords are stored only as a PBKDF2-HMAC-SHA256 hash with a per-user random
    salt (stdlib hashlib; no plaintext, no new dependency). Actions are attributed
    to a username in the hash-chained audit log. This is an offline desktop app:
    there is no runtime network or external identity provider.
    """

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(128), default="")
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, length=16), default=UserRole.PREPARER
    )
    password_hash: Mapped[str] = mapped_column(String(128))
    salt: Mapped[str] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(default=True)
    # R1 (booklet 2.1): PBKDF2 work factor stored per user so legacy hashes can be
    # verified and transparently rehashed to the current target on first login.
    password_rounds: Mapped[int] = mapped_column(Integer, default=600_000)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthSession(TimestampMixin, Base):
    """Server-side login session (R1, booklet 2.1).

    Only the SHA-256 hash of the random 256-bit bearer token is stored; the
    plaintext token is returned to the client exactly once at login. Identity is
    derived from this table, never from a client-supplied ``actor`` string.
    """

    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)


class SourceFile(TimestampMixin, Base):
    """Content-addressed source bytes stored on disk (D-06, booklet §5).

    The primary key is the SHA-256 of the bytes; ``stored_path`` points at the
    immutable file in the content-addressed store. SourceDocument references it.
    """

    __tablename__ = "source_files"
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    size: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(128), default="")
    stored_path: Mapped[str] = mapped_column(String(512))


class SourceDocument(TimestampMixin, YearOwnedMixin, Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        UniqueConstraint("year_id", "file_hash", name="uq_source_document_year_hash"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(512))
    file_hash: Mapped[str] = mapped_column(String(128))
    document_type: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    source_file_hash: Mapped[str | None] = mapped_column(
        ForeignKey("source_files.sha256", ondelete="RESTRICT"), nullable=True
    )


class MappingSourceVersion(TimestampMixin, YearOwnedMixin, Base):
    """Immutable version of the original mapping workbook for one company/year."""

    __tablename__ = "mapping_source_versions"
    __table_args__ = (
        UniqueConstraint("year_id", "version", name="uq_mapping_source_year_version"),
        UniqueConstraint("year_id", "file_hash", name="uq_mapping_source_year_hash"),
        UniqueConstraint("year_id", "request_key", name="uq_mapping_source_year_request"),
        CheckConstraint("version > 0", name="positive_mapping_source_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source_document_id: Mapped[int] = mapped_column(
        ForeignKey("source_documents.id", ondelete="RESTRICT")
    )
    file_hash: Mapped[str] = mapped_column(String(64))
    filename: Mapped[str] = mapped_column(String(512))
    version: Mapped[int] = mapped_column(Integer)
    row_count: Mapped[int] = mapped_column(Integer)
    column_count: Mapped[int] = mapped_column(Integer)
    request_key: Mapped[str] = mapped_column(String(128))
    preview_id: Mapped[str] = mapped_column(String(36))
    created_by: Mapped[str] = mapped_column(String(128), default="")


class MappingSourceEntry(YearOwnedMixin, Base):
    """Parsed, row-preserving fields from one immutable mapping-source version."""

    __tablename__ = "mapping_source_entries"
    __table_args__ = (
        UniqueConstraint(
            "mapping_version_id", "source_row", name="uq_mapping_source_version_row"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    mapping_version_id: Mapped[int] = mapped_column(
        ForeignKey("mapping_source_versions.id", ondelete="RESTRICT"), index=True
    )
    source_row: Mapped[int] = mapped_column(Integer)
    account_code: Mapped[str] = mapped_column(String(64), default="", index=True)
    t1_code: Mapped[str] = mapped_column(String(64), default="")
    cap_class: Mapped[str] = mapped_column(String(128), default="")
    t4_code: Mapped[str] = mapped_column(String(64), default="")
    t4_name: Mapped[str] = mapped_column(String(512), default="")
    entry_type: Mapped[str] = mapped_column(String(32), default="")
    note_raw: Mapped[str] = mapped_column(String(64), default="")
    note_number: Mapped[str] = mapped_column(String(64), default="")
    note_title: Mapped[str] = mapped_column(String(512), default="")
    subnote_title: Mapped[str] = mapped_column(String(512), default="")
    formula_keys_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    raw_values_json: Mapped[list[str | None]] = mapped_column(JSON, default=list)


class MappingSourcePreview(TimestampMixin, YearOwnedMixin, Base):
    """Short-lived, actor/year/file-bound preview; confirmation re-uploads bytes."""

    __tablename__ = "mapping_source_previews"
    preview_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    file_hash: Mapped[str] = mapped_column(String(64))
    filename: Mapped[str] = mapped_column(String(512))
    preview_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("mapping_source_versions.id", ondelete="RESTRICT"), nullable=True
    )


class MappingSourceReceipt(TimestampMixin, YearOwnedMixin, Base):
    """Idempotency receipt bound to one exact preview, file and request key."""

    __tablename__ = "mapping_source_receipts"
    __table_args__ = (
        UniqueConstraint("year_id", "request_key", name="uq_mapping_source_receipt_request"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    preview_id: Mapped[str] = mapped_column(
        ForeignKey("mapping_source_previews.preview_id", ondelete="RESTRICT")
    )
    mapping_version_id: Mapped[int] = mapped_column(
        ForeignKey("mapping_source_versions.id", ondelete="RESTRICT")
    )
    file_hash: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(128))


class LedgerSourceVersion(TimestampMixin, YearOwnedMixin, Base):
    """Immutable 1404 ledger import snapshot bound to one mapping version."""

    __tablename__ = "ledger_source_versions"
    __table_args__ = (
        UniqueConstraint("year_id", "version", name="uq_ledger_source_year_version"),
        UniqueConstraint(
            "year_id",
            "source_document_id",
            "mapping_version_id",
            "version",
            name="uq_ledger_source_document_mapping_version",
        ),
        CheckConstraint("version > 0", name="positive_ledger_source_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source_document_id: Mapped[int] = mapped_column(
        ForeignKey("source_documents.id", ondelete="RESTRICT")
    )
    mapping_version_id: Mapped[int] = mapped_column(
        ForeignKey("mapping_source_versions.id", ondelete="RESTRICT")
    )
    file_hash: Mapped[str] = mapped_column(String(64))
    filename: Mapped[str] = mapped_column(String(512))
    version: Mapped[int] = mapped_column(Integer)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    comparative_row_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_row_count: Mapped[int] = mapped_column(Integer, default=0)
    matched_count: Mapped[int] = mapped_column(Integer, default=0)
    ambiguous_count: Mapped[int] = mapped_column(Integer, default=0)
    unmatched_count: Mapped[int] = mapped_column(Integer, default=0)
    incomplete_count: Mapped[int] = mapped_column(Integer, default=0)
    extension_cell_count: Mapped[int] = mapped_column(Integer, default=0)
    formula_cell_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(String(128), default="")


class LedgerSourcePreview(TimestampMixin, YearOwnedMixin, Base):
    """Short-lived exact-file preview, bound to actor, year and mapping version."""

    __tablename__ = "ledger_source_previews"
    preview_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    mapping_version_id: Mapped[int] = mapped_column(
        ForeignKey("mapping_source_versions.id", ondelete="RESTRICT")
    )
    file_hash: Mapped[str] = mapped_column(String(64))
    filename: Mapped[str] = mapped_column(String(512))
    preview_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"), nullable=True
    )


class LedgerSourceReceipt(TimestampMixin, YearOwnedMixin, Base):
    """Idempotency receipt for one exact ledger preview and import version."""

    __tablename__ = "ledger_source_receipts"
    __table_args__ = (
        UniqueConstraint("year_id", "request_key", name="uq_ledger_source_receipt_request"),
        UniqueConstraint("preview_id", name="uq_ledger_source_receipt_preview"),
        UniqueConstraint(
            "ledger_source_version_id", name="uq_ledger_source_receipt_version"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    preview_id: Mapped[str] = mapped_column(
        ForeignKey("ledger_source_previews.preview_id", ondelete="RESTRICT")
    )
    ledger_source_version_id: Mapped[int] = mapped_column(
        ForeignKey("ledger_source_versions.id", ondelete="RESTRICT")
    )
    file_hash: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(128))


class LedgerBalanceTransfer(TimestampMixin, YearOwnedMixin, Base):
    """Immutable two-sided reallocation overlay for one confirmed source row.

    Both signed legs are stored in one database row, so the pair is atomic:
    there is no committed state in which only one side exists.
    """

    __tablename__ = "ledger_balance_transfers"
    __table_args__ = (
        UniqueConstraint("year_id", "request_key", name="uq_ledger_balance_transfer_request"),
        CheckConstraint("amount_rial > 0", name="positive_transfer_amount"),
        CheckConstraint(
            "amount_rial <= 9223372036854775807", name="transfer_amount_int64_max"
        ),
        CheckConstraint(
            "amount_rial = CAST(amount_rial AS BIGINT)", name="transfer_amount_integral"
        ),
        CheckConstraint(
            "origin_delta_rial = CAST(origin_delta_rial AS BIGINT)",
            name="transfer_origin_delta_integral",
        ),
        CheckConstraint(
            "destination_delta_rial = CAST(destination_delta_rial AS BIGINT)",
            name="transfer_destination_delta_integral",
        ),
        CheckConstraint(
            "origin_mapping_entry_id <> destination_mapping_entry_id",
            name="transfer_distinct_mapping_entries",
        ),
        CheckConstraint(
            "origin_delta_rial IN (-amount_rial, amount_rial)",
            name="transfer_origin_delta_matches_amount",
        ),
        CheckConstraint(
            "destination_delta_rial = -origin_delta_rial",
            name="transfer_legs_balance",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    ledger_source_version_id: Mapped[int] = mapped_column(
        ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"), index=True
    )
    ledger_balance_id: Mapped[int] = mapped_column(
        ForeignKey("ledger_balances.id", ondelete="RESTRICT"), index=True
    )
    origin_mapping_entry_id: Mapped[int] = mapped_column(
        ForeignKey("mapping_source_entries.id", ondelete="RESTRICT")
    )
    destination_mapping_entry_id: Mapped[int] = mapped_column(
        ForeignKey("mapping_source_entries.id", ondelete="RESTRICT"), index=True
    )
    actor_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    amount_rial: Mapped[int] = mapped_column(ExactRialInt64())
    origin_delta_rial: Mapped[int] = mapped_column(ExactRialInt64())
    destination_delta_rial: Mapped[int] = mapped_column(ExactRialInt64())
    request_key: Mapped[str] = mapped_column(String(128))
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)


class AccountVersion(TimestampMixin, YearOwnedMixin, Base):
    __tablename__ = "account_versions"
    __table_args__ = (
        UniqueConstraint("year_id", "account_code", "version", name="uq_account_year_code_version"),
        CheckConstraint("version > 0", name="positive_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    account_code: Mapped[str] = mapped_column(String(64), index=True)
    account_name: Mapped[str] = mapped_column(String(512))
    version: Mapped[int] = mapped_column(Integer, default=1)
    t1: Mapped[str | None] = mapped_column(String(128))
    t2: Mapped[str | None] = mapped_column(String(128))
    t3: Mapped[str | None] = mapped_column(String(128))
    t4: Mapped[str | None] = mapped_column(String(128))
    nature: Mapped[str | None] = mapped_column(String(64))


class LedgerBalance(TimestampMixin, YearOwnedMixin, Base):
    """Persisted account balance from a source ledger import (D-01, booklet §5).

    Money is exact integer rial via the ``Rial`` TypeDecorator (P-02). Codes are
    text (P-03). **One row per source ledger row** (raw, never aggregated on
    import) so every figure drills down to its exact file/sheet/row (D3, P-01).
    Unique per ``(year_id, source_document_id, source_row, import_version)``; a new
    import for a Draft year creates a new version rather than mutating the prior
    snapshot. Account-level totals are computed in the service layer.
    """

    __tablename__ = "ledger_balances"
    __table_args__ = (
        UniqueConstraint(
            "year_id",
            "source_document_id",
            "source_row",
            "import_version",
            name="uq_ledger_balance_year_source_row_version",
        ),
        CheckConstraint("import_version > 0", name="positive_import_version"),
        CheckConstraint("source_row > 0", name="positive_source_row"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source_document_id: Mapped[int] = mapped_column(
        ForeignKey("source_documents.id", ondelete="RESTRICT"), index=True
    )
    ledger_source_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("ledger_source_versions.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    mapping_source_entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("mapping_source_entries.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    mapping_status: Mapped[str] = mapped_column(
        String(32), default="not_resolved", server_default="not_resolved"
    )
    mapping_candidate_entry_ids_json: Mapped[list[int]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    source_sheet: Mapped[str] = mapped_column(String(128))
    source_row: Mapped[int] = mapped_column(Integer)
    import_version: Mapped[int] = mapped_column(Integer, default=1)
    account_full_code: Mapped[str] = mapped_column(String(64), index=True)
    general_code: Mapped[str] = mapped_column(String(64), default="")
    subsidiary_code: Mapped[str] = mapped_column(String(64), default="")
    detail1_code: Mapped[str] = mapped_column(String(128), default="")
    detail2_code: Mapped[str] = mapped_column(String(128), default="")
    detail3_code: Mapped[str] = mapped_column(String(128), default="")
    detail4_code: Mapped[str] = mapped_column(String(128), default="")
    detail5_code: Mapped[str] = mapped_column(String(128), default="", server_default="")
    detail5_name: Mapped[str] = mapped_column(String(512), default="", server_default="")
    account_name: Mapped[str] = mapped_column(String(512))
    opening: Mapped[Decimal] = mapped_column(Rial(), default=Decimal(0))
    debit: Mapped[Decimal] = mapped_column(Rial(), default=Decimal(0))
    credit: Mapped[Decimal] = mapped_column(Rial(), default=Decimal(0))
    closing: Mapped[Decimal] = mapped_column(Rial(), default=Decimal(0))
    statement_balance: Mapped[Decimal | None] = mapped_column(Rial(), nullable=True, default=None)
    period_turnover: Mapped[Decimal | None] = mapped_column(Rial(), nullable=True, default=None)
    source_columns_json: Mapped[list[str | None]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    source_formulas_json: Mapped[list[dict[str, str | None]]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    # Note assigned by the source row itself (R3): one account may feed several
    # notes, so the row's own assignment must survive the import.
    source_note: Mapped[str] = mapped_column(String(32), default="", server_default="")
    # Detail-note (یادداشت جزء) the source row assigns: the disclosure display
    # line this row belongs to (Q1, booklet 3.1). Grouping key for note tables.
    source_detail_note: Mapped[str] = mapped_column(String(256), default="", server_default="")
    # Non-contract cells are preserved as raw source metadata, not promoted to detail levels.
    source_extensions_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    entry_type: Mapped[str] = mapped_column(String(32), default="")


class NoteDefinition(TimestampMixin, YearOwnedMixin, Base):
    __tablename__ = "note_definitions"
    __table_args__ = (
        UniqueConstraint("year_id", "note_number", "version", name="uq_note_year_number_version"),
        CheckConstraint("version > 0", name="positive_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    note_number: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(512))
    version: Mapped[int] = mapped_column(Integer, default=1)
    configuration_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rows: Mapped[list[NoteRow]] = relationship(back_populates="note", cascade="all, delete-orphan")


class NoteRow(TimestampMixin, Base):
    __tablename__ = "note_rows"
    __table_args__ = (
        UniqueConstraint("note_id", "row_order", name="uq_note_row_order"),
        CheckConstraint("row_order >= 0", name="nonnegative_row_order"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(
        ForeignKey("note_definitions.id", ondelete="CASCADE"), index=True
    )
    row_order: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(512))
    formula_logic: Mapped[str | None] = mapped_column(Text)
    sorting_rule_id: Mapped[str | None] = mapped_column(String(128))
    note: Mapped[NoteDefinition] = relationship(back_populates="rows")


class MappingRule(TimestampMixin, YearOwnedMixin, Base):
    __tablename__ = "mapping_rules"
    __table_args__ = (
        UniqueConstraint("year_id", "rule_key", "version", name="uq_mapping_year_key_version"),
        CheckConstraint("version > 0", name="positive_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    rule_key: Mapped[str] = mapped_column(String(128))
    version: Mapped[int] = mapped_column(Integer, default=1)
    account_code: Mapped[str] = mapped_column(String(64), index=True)
    target_note_id: Mapped[int] = mapped_column(
        ForeignKey("note_definitions.id", ondelete="RESTRICT")
    )
    mapping_type: Mapped[str] = mapped_column(String(32))
    target_note: Mapped[NoteDefinition] = relationship()


class WorkspaceIdentity(Base):
    """Opaque per-year identity. Parent/number/config live only in revisions."""

    __tablename__ = "workspace_identities"
    __table_args__ = (
        UniqueConstraint("year_id", "kind", "legacy_id", name="uq_workspace_legacy_identity"),
        CheckConstraint("kind IN ('note', 'row', 'mapping')", name="workspace_identity_kind"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    year_id: Mapped[int] = mapped_column(
        ForeignKey("fiscal_years.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    legacy_id: Mapped[int | None] = mapped_column(Integer)


class WorkspaceRevision(Base):
    """Canonical complete immutable graph; no historical parent/config overwrite."""

    __tablename__ = "workspace_revisions"
    __table_args__ = (CheckConstraint("revision > 0", name="workspace_revision_positive"),)
    year_id: Mapped[int] = mapped_column(
        ForeignKey("fiscal_years.id", ondelete="RESTRICT"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_fingerprint: Mapped[str] = mapped_column(String(64))
    digest: Mapped[str] = mapped_column(String(64))
    document: Mapped[str] = mapped_column(Text)


class WorkspaceCommand(Base):
    """Immutable successful draft command receipt; actor is server authenticated."""

    __tablename__ = "workspace_commands"
    __table_args__ = (
        ForeignKeyConstraint(
            ["year_id", "revision"],
            ["workspace_revisions.year_id", "workspace_revisions.revision"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("revision > 0", name="workspace_command_revision_positive"),
    )
    year_id: Mapped[int] = mapped_column(
        ForeignKey("fiscal_years.id", ondelete="RESTRICT"), primary_key=True
    )
    actor: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    command_hash: Mapped[str] = mapped_column(String(64))
    revision: Mapped[int] = mapped_column(Integer)


class WorkspaceSeal(Base):
    """Opt-in permanent legacy-write refusal, NOT financial runtime activation."""

    __tablename__ = "workspace_seals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["year_id", "revision"],
            ["workspace_revisions.year_id", "workspace_revisions.revision"],
            ondelete="RESTRICT",
        ),
    )
    year_id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String(128))
    digest: Mapped[str] = mapped_column(String(64))


class WorkspaceWriterBarrier(Base):
    """Singleton visibility barrier for PostgreSQL pre-seal MVCC snapshots."""

    __tablename__ = "workspace_writer_barrier"
    __table_args__ = (
        CheckConstraint("id = 1", name="workspace_barrier_singleton"),
        CheckConstraint("generation >= 0", name="workspace_barrier_nonnegative"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    generation: Mapped[int] = mapped_column(Integer)


class WorkspaceHead(Base):
    """03C cannot activate a financial year: DB enforces draft-only state."""

    __tablename__ = "workspace_heads"
    __table_args__ = (
        CheckConstraint("revision >= 0", name="workspace_head_nonnegative"),
        CheckConstraint("mode = 'draft'", name="workspace_draft_only"),
    )
    year_id: Mapped[int] = mapped_column(
        ForeignKey("fiscal_years.id", ondelete="RESTRICT"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(Integer, default=0)
    mode: Mapped[str] = mapped_column(String(16), default="draft")


class FinancialStatement(TimestampMixin, YearOwnedMixin, Base):
    __tablename__ = "financial_statements"
    __table_args__ = (
        UniqueConstraint(
            "year_id", "statement_type", "version", name="uq_statement_year_type_version"
        ),
        CheckConstraint("version > 0", name="positive_version"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    statement_type: Mapped[StatementType] = mapped_column(Enum(StatementType, native_enum=False))
    version: Mapped[int] = mapped_column(Integer, default=1)
    presentation_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    lines: Mapped[list[StatementLine]] = relationship(
        back_populates="statement", cascade="all, delete-orphan"
    )


class StatementLine(TimestampMixin, Base):
    __tablename__ = "statement_lines"
    __table_args__ = (
        UniqueConstraint("statement_id", "line_order", name="uq_statement_line_order"),
        CheckConstraint("line_order >= 0", name="nonnegative_line_order"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    statement_id: Mapped[int] = mapped_column(
        ForeignKey("financial_statements.id", ondelete="CASCADE"), index=True
    )
    line_order: Mapped[int] = mapped_column(Integer)
    line_label: Mapped[str] = mapped_column(String(512))
    target_note_id: Mapped[int | None] = mapped_column(
        ForeignKey("note_definitions.id", ondelete="RESTRICT")
    )
    mapped_total: Mapped[Decimal | None] = mapped_column(Rial())
    lineage_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    statement: Mapped[FinancialStatement] = relationship(back_populates="lines")
    target_note: Mapped[NoteDefinition | None] = relationship()


def _resolve_parent_year_id(
    obj: Any, session: Session, rel_attr: str, fk_attr: str, parent_cls: type[Any]
) -> int | None:
    parent = getattr(obj, rel_attr, None)
    if parent is not None:
        return parent.year_id
    fk_val = getattr(obj, fk_attr, None)
    if fk_val is not None:
        return session.scalar(select(parent_cls.year_id).where(parent_cls.id == fk_val))
    return None


def _year_id_for(obj: object, session: Session) -> int | None:
    if isinstance(obj, FiscalYear):
        return obj.id
    if isinstance(obj, YearOwnedMixin):
        return obj.year_id
    if isinstance(obj, NoteRow):
        return _resolve_parent_year_id(obj, session, "note", "note_id", NoteDefinition)
    if isinstance(obj, StatementLine):
        return _resolve_parent_year_id(
            obj, session, "statement", "statement_id", FinancialStatement
        )
    return None


_PROTECTED_YEAR_STATUSES = {FiscalYearStatus.APPROVED, FiscalYearStatus.LOCKED}


def _company_has_protected_year(session: Session, company_id: int) -> bool:
    status = session.scalar(
        select(FiscalYear.status)
        .where(
            FiscalYear.company_id == company_id,
            FiscalYear.status.in_(_PROTECTED_YEAR_STATUSES),
        )
        .limit(1)
    )
    return status is not None


@event.listens_for(Session, "before_flush")
def enforce_audit_invariants(session: Session, _flush_context, _instances) -> None:
    # Consult persisted evidence, not mutable/expired in-memory attributes.
    for obj in session.dirty | session.deleted:
        column = (
            StatementLine.lineage_json
            if isinstance(obj, StatementLine)
            else FinancialStatement.presentation_json
            if isinstance(obj, FinancialStatement)
            else None
        )
        if column is not None and obj.id is not None:
            with session.no_autoflush:
                captured = session.scalar(select(column).where(type(obj).id == obj.id))
            if captured is not None:
                raise ValueError("captured statement is immutable; build a new version")
    for obj in session.new:
        if isinstance(obj, StatementLine) and obj.statement_id is not None:
            with session.no_autoflush:
                captured = session.scalar(
                    select(FinancialStatement.presentation_json).where(
                        FinancialStatement.id == obj.statement_id
                    )
                )
            if captured is not None:
                raise ValueError("captured statement is immutable; build a new version")
    for obj in session.deleted:
        if isinstance(obj, FiscalYear) and obj.status in _PROTECTED_YEAR_STATUSES:
            raise ValueError(
                f"Fiscal year {obj.id} is {obj.status.value.lower()} and cannot be deleted"
            )

    for obj in session.dirty:
        if (
            isinstance(obj, Company)
            and obj.id is not None
            and _company_has_protected_year(session, obj.id)
        ):
            raise ValueError(
                f"Company {obj.id} has approved or locked fiscal years and cannot be mutated"
            )

        if not isinstance(obj, FiscalYear):
            continue

        state = inspect(obj)
        status_history = state.attrs.status.history
        old_status = status_history.deleted[0] if status_history.deleted else obj.status
        if status_history.deleted:
            allowed = {
                FiscalYearStatus.DRAFT: {FiscalYearStatus.APPROVED},
                FiscalYearStatus.APPROVED: {FiscalYearStatus.LOCKED},
                FiscalYearStatus.LOCKED: {FiscalYearStatus.APPROVED},
            }
            if obj.status not in allowed[old_status]:
                raise ValueError(
                    f"Invalid fiscal-year transition: {old_status.value} -> {obj.status.value}"
                )
            if old_status == FiscalYearStatus.LOCKED and obj.status == FiscalYearStatus.APPROVED:
                approved_reopen = session.scalar(
                    select(ReopenRequest.id)
                    .where(
                        ReopenRequest.year_id == obj.id,
                        ReopenRequest.status == "approved",
                    )
                    .limit(1)
                )
                if approved_reopen is None:
                    raise ValueError(
                        f"Fiscal year {obj.id} is locked; reopening requires an approved ReopenRequest"
                    )

        protected_metadata_changed = state.attrs.company.history.has_changes() or any(
            state.attrs[field].history.has_changes() for field in ("company_id", "year")
        )
        if old_status in _PROTECTED_YEAR_STATUSES and protected_metadata_changed:
            raise ValueError(
                f"Fiscal year {obj.id} is {old_status.value.lower()} and its identity cannot be mutated"
            )

    for obj in session.deleted:
        if (
            isinstance(obj, Company)
            and obj.id is not None
            and _company_has_protected_year(session, obj.id)
        ):
            raise ValueError(
                f"Company {obj.id} has approved or locked fiscal years and cannot be deleted"
            )

    protected = session.new | session.dirty | session.deleted
    for obj in protected:
        if isinstance(obj, FiscalYear):
            continue
        # A ReopenRequest is the authorized mechanism to act on a locked year
        # (ADR-016); creating/approving it must not be blocked by the year guard.
        if isinstance(obj, ReopenRequest):
            continue
        year_id = _year_id_for(obj, session)
        if year_id is None:
            continue
        status = session.scalar(select(FiscalYear.status).where(FiscalYear.id == year_id))
        if status in {FiscalYearStatus.APPROVED, FiscalYearStatus.LOCKED}:
            raise ProtectedYearError(
                f"Fiscal year {year_id} is {status.value.lower()} and cannot be mutated"
            )

        if isinstance(obj, MappingRule):
            target_year_id = _resolve_parent_year_id(
                obj, session, "target_note", "target_note_id", NoteDefinition
            )
            if target_year_id != obj.year_id:
                raise ValueError("Mapping rule and target note must belong to the same fiscal year")
        if isinstance(obj, StatementLine) and obj.target_note_id is not None:
            target_year_id = _resolve_parent_year_id(
                obj, session, "target_note", "target_note_id", NoteDefinition
            )
            if target_year_id != year_id:
                raise ValueError(
                    "Statement line and target note must belong to the same fiscal year"
                )
