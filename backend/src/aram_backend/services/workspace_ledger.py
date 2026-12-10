"""Pure workbook ledger adapter; not an import authorization or DB writer."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot
from aram_backend.domain.normalization import NormalizationError
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.services.workspace_workbook import CellError, read_workbook


@dataclass(frozen=True)
class LedgerValidation:
    records: tuple[LedgerRecord, ...] = ()
    errors: tuple[CellError, ...] = ()
    ledger_mode: str | None = None


def validate_ledger(
    content: bytes, *, company_id: int, year_id: int, fiscal_year: int
) -> LedgerValidation:
    """Resolve full versus subsidiary keys without losing exact source values.

    Scope comes from a trusted caller, not the uploaded Period. The common codec
    is always run here, so forged WorkbookData cannot bypass structural checks.
    Success does NOT prove current DB head/source, graph validity or safe apply.
    """
    if any(type(value) is not int or value <= 0 for value in (company_id, year_id, fiscal_year)):
        raise ValueError("positive integer trusted scope required")
    workbook = read_workbook(content)
    if workbook.errors:
        return LedgerValidation(errors=workbook.errors)
    period = workbook.rows("Period")[0]
    errors: list[CellError] = []
    period_row = dict(workbook.locations)["Period"][0]
    for column, expected in (
        ("company_id", company_id),
        ("year_id", year_id),
        ("fiscal_year", fiscal_year),
    ):
        if period[column] != str(expected):
            errors.append(
                CellError(
                    "Period",
                    period_row,
                    column,
                    "scope",
                    "دوره فایل با شرکت و سال انتخاب‌شده یکسان نیست",
                )
            )
    if errors:
        return LedgerValidation(errors=tuple(errors))
    mode = period["ledger_mode"]
    records: list[LedgerRecord] = []
    for row_number, row in zip(
        dict(workbook.locations)["Ledger"], workbook.rows("Ledger"), strict=True
    ):
        before = len(errors)
        for column in ("subsidiary_code", "opening", "debit", "credit", "closing"):
            if not row[column]:
                errors.append(
                    CellError(
                        "Ledger",
                        row_number,
                        column,
                        "required",
                        "مقدار الزامی خالی است؛ مقدار خالی صفر نیست",
                    )
                )
        try:
            levels = ledger_to_pilot(
                kol=row["general_code"],
                hesab=row["subsidiary_code"],
                t1=row["detail1_code"],
                t2=row["detail2_code"],
                t3=row["detail3_code"],
                t4=row["detail4_code"],
                row=row_number,
            )
        except NormalizationError:
            errors.append(
                CellError(
                    "Ledger",
                    row_number,
                    "subsidiary_code",
                    "account_codes",
                    "اجزای کد حساب معتبر نیستند",
                )
            )
            continue
        for column, normalized in zip(
            (
                "general_code",
                "subsidiary_code",
                "detail1_code",
                "detail2_code",
                "detail3_code",
                "detail4_code",
            ),
            levels.as_tuple(),
            strict=True,
        ):
            if row[column] != normalized:
                errors.append(
                    CellError(
                        "Ledger",
                        row_number,
                        column,
                        "exact_code",
                        "کد باید بدون تغییر یا نرمال‌سازی ضمنی قابل نگهداری باشد",
                    )
                )
        if canonical_full_code(levels) != row["account_code"]:
            errors.append(
                CellError(
                    "Ledger",
                    row_number,
                    "account_code",
                    "account_identity",
                    "کد کامل حساب با اجزای کل و معین سازگار نیست",
                )
            )
        if len(errors) != before:
            continue
        records.append(
            LedgerRecord(
                row_number=row_number,
                account_code=levels.subsidiary_code,
                general_code=levels.general_code,
                account_name=row["account_name"],
                source_year=fiscal_year,
                entry_type=row["entry_type"],
                t1_code=levels.detail1_code,
                t2_code=levels.detail2_code,
                t3_code=levels.detail3_code,
                t4_code=levels.detail4_code,
                opening=Decimal(row["opening"]),
                debit=Decimal(row["debit"]),
                credit=Decimal(row["credit"]),
                closing=Decimal(row["closing"]),
                statement_balance=Decimal(row["statement_balance"])
                if row["statement_balance"]
                else None,
                source_note=row["source_note"],
                source_detail_note=row["source_detail_note"],
            )
        )
    if errors:
        return LedgerValidation(errors=tuple(errors))
    return LedgerValidation(records=tuple(records), ledger_mode=mode)
