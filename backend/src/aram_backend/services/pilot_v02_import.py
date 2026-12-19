"""Import the explicit Pilot v0.2 contract as raw, versioned ledger rows."""

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import PurePath
from typing import Any
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from aram_backend.domain.normalization import normalize_code
from aram_backend.ingestion import register_source_document
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.models import AuditEntry, Company, FiscalYear, FiscalYearStatus, LedgerBalance
from aram_backend.pilot_workbook_v02 import (
    mapping_effects_from_sheets,
    read_v02,
    validate_v02_sheets,
)
from aram_backend.services.audit import append_entry
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.source_store import SourceStore
from aram_backend.services.workspace_identity import lock_capture

ACTION = "import_pilot_v02"
AMOUNTS = ("opening", "debit", "credit", "closing")


def _raw_record(physical_row: int, row: dict[str, Any]) -> LedgerRecord:
    """Use the physical Accounts row for drill-down into the retained workbook."""
    general = row["general_code"] or ""
    subsidiary = row["subsidiary_code"] or ""
    if not subsidiary or general + subsidiary != row["account_full_code"]:
        raise ValueError(f"Accounts row {physical_row}: full account code disagrees with hierarchy")
    details = [row[f"detail{level}_code"] or "" for level in range(1, 6)]
    for label, value, limit in (
        ("general_code", general, 64),
        ("account_full_code", general + subsidiary, 64),
        ("account_name", row["account_name"] or "", 512),
        ("detail5_name", row["detail5_name"] or "", 512),
        ("entry_type", row["entry_type"], 32),
        *((f"detail{i}_code", code, 128) for i, code in enumerate(details, 1)),
    ):
        if (
            not isinstance(value, str)
            or len(value) > limit
            or "\x00" in value
            or value != value.strip()
        ):
            raise ValueError(f"Accounts row {physical_row}: invalid {label}")
    for code in (general, subsidiary, *details):
        if code and code != normalize_code(code, row=physical_row, field="account hierarchy"):
            raise ValueError(f"Accounts row {physical_row}: account code would be normalized")
    values = {field: Decimal(str(row[field])) for field in AMOUNTS}
    if any(
        value != value.to_integral_value() or not -(2**63) <= value < 2**63
        for value in values.values()
    ):
        raise ValueError(f"Accounts row {physical_row}: amount is outside exact integer rial range")
    return LedgerRecord(
        row_number=physical_row,
        account_code=subsidiary,
        general_code=general,
        account_name=row["account_name"] or "",
        source_year=row["fiscal_year"],
        entry_type=row["entry_type"],
        t1_code=details[0],
        t2_code=details[1],
        t3_code=details[2],
        t4_code=details[3],
        t5_code=details[4],
        t5_name=row["detail5_name"] or "",
        opening=values["opening"],
        debit=values["debit"],
        credit=values["credit"],
        closing=values["closing"],
    )


def import_pilot_v02(
    engine: Engine,
    *,
    company_id: int,
    content: bytes,
    store: SourceStore,
    filename: str,
    actor: str,
    excluded_system_accounts: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Apply all declared periods in one transaction and retain an immutable receipt."""
    if (
        PurePath(filename).suffix.lower() != ".xlsx"
        or len(filename) > 512
        or "/" in filename
        or "\\" in filename
        or "\x00" in filename
    ):
        raise ValueError("A valid XLSX basename is required")
    if not actor:
        raise ValueError("An authenticated actor is required")
    try:
        sheets = read_v02(content)
    except (ValueError, OSError, KeyError, BadZipFile, InvalidFileException) as exc:
        raise ValueError("Invalid Pilot v0.2 workbook") from exc
    result = validate_v02_sheets(sheets, excluded_system_accounts=excluded_system_accounts)
    if not result.valid:
        first = next(issue for issue in result.issues if issue.severity == "ERROR")
        raise ValueError(f"{first.sheet} row {first.row}: {first.code} ({first.field})")
    declared = {row["company_code"] for _, row in sheets["Company"]}
    if len(declared) != 1:
        raise ValueError("Workbook must contain exactly the selected company")
    company_code = declared.pop()
    years = sorted(row["fiscal_year"] for _, row in sheets["Company"])
    by_year = defaultdict(list)
    for physical, row in sheets["Accounts"]:
        by_year[row["fiscal_year"]].append(_raw_record(physical, row))
    if any(not by_year[year] for year in years):
        raise ValueError("Every declared year must contain at least one ledger row")
    effects_by_year = defaultdict(list)
    for effect in mapping_effects_from_sheets(sheets):
        effects_by_year[effect["fiscal_year"]].append(effect)
    file_hash = sha256(content).hexdigest()

    with engine.connect() as connection, connection.begin():
        lock_capture(connection)
        with Session(bind=connection) as session:
            company = session.get(Company, company_id)
            if company is None or company.code != company_code:
                raise ValueError("Workbook company does not match the selected company")
            # Find the immutable file receipt before checking current period status.
            prior_entries = session.scalars(
                select(AuditEntry)
                .join(FiscalYear, AuditEntry.year_id == FiscalYear.id)
                .where(FiscalYear.company_id == company_id, AuditEntry.action == ACTION)
                .order_by(AuditEntry.id.desc())
            )
            for entry in prior_entries:
                if entry.payload_json and entry.payload_json.get("file_hash") == file_hash:
                    return entry.payload_json

            periods_by_year = {
                period.year: period
                for period in session.scalars(
                    select(FiscalYear).where(
                        FiscalYear.company_id == company_id, FiscalYear.year.in_(years)
                    )
                )
            }
            if any(year not in periods_by_year for year in years):
                raise ValueError(
                    "Every workbook period must already exist for the selected company"
                )
            if any(period.status != FiscalYearStatus.DRAFT for period in periods_by_year.values()):
                raise ValueError("Workbook import requires all selected periods to be Draft")

            periods = []
            for year in years:
                year_id = periods_by_year[year].id
                source = register_source_document(
                    session,
                    year_id=year_id,
                    filename=filename,
                    document_type="pilot_workbook_v02",
                    content=content,
                    store=store,
                )
                version = (
                    session.scalar(
                        select(func.max(LedgerBalance.import_version)).where(
                            LedgerBalance.year_id == year_id
                        )
                    )
                    or 0
                ) + 1
                count = import_ledger_balances(
                    session,
                    year_id=year_id,
                    source_document_id=source.id,
                    records=by_year[year],
                    source_sheet="Accounts",
                    import_version=version,
                )
                periods.append(
                    dict(
                        year_id=year_id,
                        fiscal_year=year,
                        comparative=year < years[-1],
                        source_document_id=source.id,
                        import_version=version,
                        raw_rows=count,
                        mapping_effects=effects_by_year[year],
                    )
                )
            receipt = dict(company_id=company_id, file_hash=file_hash, periods=periods)
            append_entry(
                session,
                action=ACTION,
                actor=actor,
                year_id=periods_by_year[years[-1]].id,
                payload=receipt,
                retain_payload=True,
            )
            return receipt
