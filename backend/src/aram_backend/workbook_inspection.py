from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from aram_backend.domain.normalization import normalize_fa


MAX_WORKSHEETS = 100
MAX_HEADER_COLUMNS = 256


@dataclass(frozen=True)
class WorkbookInspection:
    document_type: str
    sheet_names: tuple[str, ...]
    data_sheet: str | None
    header_row: int | None
    headers: tuple[str, ...]


class WorkbookInspectionError(ValueError):
    """Raised when an XLSX source does not match an accepted source profile."""


_TABULAR_PROFILES = {
    "general_ledger": {
        "sheet": "Source",
        "header_row": 2,
        "required_headers": frozenset(
            {
                "حساب",
                "ACCOUNT_NAME",
                "year",
                "نوع",
                "T1_CODE",
                "T2_CODE",
                "T3_CODE",
                "T4_CODE",
                "OPENING",
                "Debit",
                "Credit",
                "CLOSING",
            }
        ),
    },
    "mapping": {
        "sheet": "Data",
        "header_row": 1,
        "required_headers": frozenset(
            {
                "کد حساب",
                "نوع",
                "کد یادداشت",
                "شرح یادداشت",
                "فرمول یادداشت اصلی",
                "فرمول یادداشت فرعی",
            }
        ),
    },
}

_PRIMARY_STATEMENT_SHEETS = frozenset(
    {"سودوزيان", "وضعيت مالي", "حقوق مالكانه", "جريان هاي نقدي"}
)


def inspect_xlsx(content: bytes, *, document_type: str) -> WorkbookInspection:
    """Validate workbook structure without importing rows or evaluating formulas."""

    if not content:
        raise WorkbookInspectionError("workbook must not be empty")
    if document_type not in {*_TABULAR_PROFILES, "financial_statement"}:
        raise WorkbookInspectionError("document type has no XLSX inspection profile")

    try:
        workbook = load_workbook(
            BytesIO(content), read_only=True, data_only=False, keep_links=False
        )
    except (BadZipFile, InvalidFileException, OSError, ValueError) as exc:
        raise WorkbookInspectionError("invalid or unreadable XLSX workbook") from exc

    try:
        sheet_names = tuple(workbook.sheetnames)
        if len(sheet_names) > MAX_WORKSHEETS:
            raise WorkbookInspectionError("workbook contains too many worksheets")

        if document_type == "financial_statement":
            actual_normalized = {normalize_fa(name) for name in sheet_names}
            missing = {
                normalize_fa(name) for name in _PRIMARY_STATEMENT_SHEETS
            }.difference(actual_normalized)
            if missing:
                raise WorkbookInspectionError(
                    f"financial statement workbook is missing sheets: {sorted(missing)}"
                )
            return WorkbookInspection(
                document_type=document_type,
                sheet_names=sheet_names,
                data_sheet=None,
                header_row=None,
                headers=(),
            )

        profile = _TABULAR_PROFILES[document_type]
        target_normalized = normalize_fa(profile["sheet"])
        sheets_by_normalized = {normalize_fa(name): name for name in workbook.sheetnames}
        if target_normalized not in sheets_by_normalized:
            raise WorkbookInspectionError(
                f"required worksheet is missing: {profile['sheet']}"
            )
        sheet_name = sheets_by_normalized[target_normalized]

        worksheet = workbook[sheet_name]
        header_row = profile["header_row"]
        # D-11: read-only worksheets may report max_column=None (no dimension).
        max_column = worksheet.max_column
        if max_column is None:
            max_column = MAX_HEADER_COLUMNS
        values = next(
            worksheet.iter_rows(
                min_row=header_row,
                max_row=header_row,
                max_col=min(max_column, MAX_HEADER_COLUMNS),
                values_only=True,
            ),
            (),
        )
        headers = tuple(normalize_fa(str(value)) for value in values if value is not None)
        if len(headers) != len(set(headers)):
            raise WorkbookInspectionError("header row contains duplicate names")

        required_normalized = {normalize_fa(h) for h in profile["required_headers"]}
        missing = required_normalized.difference(headers)
        if missing:
            raise WorkbookInspectionError(f"required headers are missing: {sorted(missing)}")

        return WorkbookInspection(
            document_type=document_type,
            sheet_names=sheet_names,
            data_sheet=sheet_name,
            header_row=header_row,
            headers=headers,
        )
    finally:
        workbook.close()
