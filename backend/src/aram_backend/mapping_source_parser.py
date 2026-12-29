"""Read-only parser for the original 1404 mapping workbook.

The source contract is positional and intentionally preserves the uploaded bytes.
The first twelve Data-sheet columns are the reviewed mapping fields; trailing
columns are retained in raw_values so a later contract revision cannot silently
discard user content.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import load_workbook
from openpyxl.cell.read_only import ReadOnlyCell

_DIGITS_AND_ARABIC_LETTERS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك",
    "01234567890123456789یک",
)


class MappingSourceParseError(ValueError):
    """A structural error in the original mapping workbook."""

    def __init__(
        self,
        message: str,
        *,
        sheet: str = "Data",
        row: int | None = None,
        column: str | None = None,
    ) -> None:
        super().__init__(message)
        self.sheet = sheet
        self.row = row
        self.column = column


@dataclass(frozen=True)
class MappingSourceIssue:
    sheet: str
    row: int
    column: str
    reason: str
    blocking: bool = True


@dataclass(frozen=True)
class MappingSourceRow:
    source_row: int
    account_code: str
    t1_code: str
    cap_class: str
    t4_code: str
    t4_name: str
    entry_type: str
    note_raw: str
    note_number: str
    note_title: str
    subnote_title: str
    formula_keys: tuple[str, str, str]
    raw_values: tuple[str | None, ...]


@dataclass(frozen=True)
class MappingSourceWorkbook:
    sheet_name: str
    source_sha256: str
    source_row_count: int
    source_column_count: int
    source_columns: tuple[str | None, ...]
    formula_cell_count: int
    rows: tuple[MappingSourceRow, ...]
    issues: tuple[MappingSourceIssue, ...]


def _raw_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _code(value: Any) -> str:
    return _raw_text(value).translate(_DIGITS_AND_ARABIC_LETTERS).strip()


def _raw_value(value: Any) -> str | None:
    if value is None:
        return None
    return _raw_text(value)


def _column_name(cell: ReadOnlyCell) -> str:
    return cell.column_letter


def parse_mapping_source_1404(content: bytes) -> MappingSourceWorkbook:
    """Parse Data sheet without evaluating formulas or rewriting the workbook."""
    if not isinstance(content, bytes) or not content:
        raise MappingSourceParseError("mapping workbook is empty")

    digest = hashlib.sha256(content).hexdigest()
    try:
        workbook = load_workbook(
            BytesIO(content),
            read_only=True,
            data_only=False,
            keep_links=False,
        )
    except Exception as exc:
        raise MappingSourceParseError("mapping workbook is not a readable XLSX file") from exc

    try:
        if "Data" not in workbook.sheetnames:
            raise MappingSourceParseError("mapping workbook must contain the Data sheet")

        sheet = workbook["Data"]
        max_column = int(sheet.max_column or 0)
        if max_column < 12 or max_column > 64:
            raise MappingSourceParseError(
                f"Data sheet must contain 12 required columns (A:L), at most 64 total; found {max_column}"
            )

        header_cells = next(
            sheet.iter_rows(min_row=1, max_row=1, max_col=max_column),
            (),
        )
        if not header_cells or not _raw_text(header_cells[0].value):
            raise MappingSourceParseError(
                "Data sheet header row is missing",
                row=1,
                column="A",
            )
        source_columns = tuple(_raw_value(cell.value) for cell in header_cells)
        expected = (
            "کد حساب",
            "T1_CODE",
            "جاری / سرمایه ای",
            "T4_CODE",
            "T4_NAME",
            "نوع",
            "کد یادداشت",
            "شرح یادداشت",
            "شرح یادداشت فرعی",
            "فرمول جاری عمرانی",
            "فرمول یادداشت اصلی",
            "فرمول یادداشت فرعی",
        )
        for index, name in enumerate(expected):
            if " ".join(_code(source_columns[index]).split()) != name:
                column = chr(ord("A") + index)
                raise MappingSourceParseError(
                    f"Data!{column}1: expected header {name}", row=1, column=column
                )

        rows: list[MappingSourceRow] = []
        issues: list[MappingSourceIssue] = []
        formula_count = 0

        for source_row, cells in enumerate(
            sheet.iter_rows(min_row=2, max_col=max_column),
            start=2,
        ):
            for cell in cells:
                if cell.data_type == "f":
                    formula_count += 1
                    raise MappingSourceParseError(
                        f"{sheet.title}!{cell.coordinate}: actual Excel formulas are not allowed; "
                        "formula keys must be plain text",
                        row=source_row,
                        column=_column_name(cell),
                    )

            if not any(_raw_text(cell.value) for cell in cells):
                continue

            values = tuple(cell.value for cell in cells)
            account_code = _code(values[0] if len(values) > 0 else None)
            t1_code = _code(values[1] if len(values) > 1 else None)
            cap_class = _raw_text(values[2] if len(values) > 2 else None)
            t4_code = _code(values[3] if len(values) > 3 else None)
            t4_name = _raw_text(values[4] if len(values) > 4 else None)
            entry_type = _code(values[5] if len(values) > 5 else None).upper()
            note_raw = _raw_text(values[6] if len(values) > 6 else None)
            note_number = _code(values[6] if len(values) > 6 else None)
            note_title = _raw_text(values[7] if len(values) > 7 else None)
            subnote_title = _raw_text(values[8] if len(values) > 8 else None)
            formula_keys = tuple(
                _raw_text(values[index] if len(values) > index else None)
                for index in (9, 10, 11)
            )

            if not account_code:
                issues.append(
                    MappingSourceIssue(
                        sheet="Data",
                        row=source_row,
                        column="A",
                        reason="کد حساب خالی است.",
                    )
                )
            if not entry_type:
                issues.append(
                    MappingSourceIssue(
                        sheet="Data",
                        row=source_row,
                        column="F",
                        reason="نوع ثبت خالی است.",
                    )
                )

            if subnote_title == "#N/A":
                issues.append(
                    MappingSourceIssue(
                        sheet="Data",
                        row=source_row,
                        column="I",
                        reason="زیریادداشت #N/A است؛ این مقصد برای تخصیص معتبر نیست.",
                        blocking=False,
                    )
                )

            rows.append(
                MappingSourceRow(
                    source_row=source_row,
                    account_code=account_code,
                    t1_code=t1_code,
                    cap_class=cap_class,
                    t4_code=t4_code,
                    t4_name=t4_name,
                    entry_type=entry_type,
                    note_raw=note_raw,
                    note_number=note_number,
                    note_title=note_title,
                    subnote_title=subnote_title,
                    formula_keys=(formula_keys[0], formula_keys[1], formula_keys[2]),
                    raw_values=tuple(_raw_value(value) for value in values),
                )
            )

        return MappingSourceWorkbook(
            sheet_name="Data",
            source_sha256=digest,
            source_row_count=len(rows),
            source_column_count=max_column,
            source_columns=source_columns,
            formula_cell_count=formula_count,
            rows=tuple(rows),
            issues=tuple(issues),
        )
    finally:
        workbook.close()
