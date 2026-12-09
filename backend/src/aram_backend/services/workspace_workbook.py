"""Versioned workbook wire codec only. No database writes or import acceptance."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from io import BytesIO
from uuid import UUID
from xml.etree.ElementTree import fromstring
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException

VERSION = "1.0"
HEADERS = {
    "Period": (
        "contract_version",
        "export_kind",
        "company_id",
        "year_id",
        "fiscal_year",
        "base_revision",
        "base_digest",
        "source_fingerprint",
        "ledger_mode",
        "file_id",
        "numbering_policy",
    ),
    "Ledger": (
        "account_code",
        "general_code",
        "subsidiary_code",
        "account_name",
        "fiscal_year",
        "entry_type",
        "detail1_code",
        "detail2_code",
        "detail3_code",
        "detail4_code",
        "opening",
        "debit",
        "credit",
        "closing",
        "statement_balance",
        "source_note",
        "source_detail_note",
    ),
    "Notes": (
        "op",
        "note_id",
        "subnote_id",
        "expected_revision",
        "position",
        "statement",
        "section",
        "note_number",
        "note_title",
        "subnote_number",
        "subnote_title",
        "configuration_patch_json",
    ),
    "Mappings": (
        "op",
        "mapping_id",
        "expected_revision",
        "account_code",
        "note_id",
        "subnote_id",
        "mapping_type",
    ),
    "FormulaRows": (
        "op",
        "row_id",
        "expected_revision",
        "note_id",
        "subnote_id",
        "row_order",
        "label",
        "formula_logic",
        "bindings_json",
    ),
}
SHEETS = ("Guide", *HEADERS)
OPS = {"add", "update", "move", "delete", "keep"}
OPERATIONS = {"Notes": OPS, "Mappings": OPS - {"move"}, "FormulaRows": OPS}
MONEY = {"opening", "debit", "credit", "closing", "statement_balance"}
MAX_BYTES = 32 * 1024 * 1024
MAX_EXPANDED = 256 * 1024 * 1024
MAX_ROWS = 250_000


@dataclass(frozen=True)
class CellError:
    sheet: str
    row: int
    column: str
    code: str
    message_fa: str


@dataclass(frozen=True)
class WorkbookData:
    # Tuples make the parse result detached from an open workbook. Values stay
    # exact text; service validation resolves retained IDs and bindings later.
    sheets: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...]
    errors: tuple[CellError, ...] = ()
    locations: tuple[tuple[str, tuple[int, ...]], ...] = ()

    def rows(self, sheet: str) -> tuple[dict[str, str], ...]:
        return tuple(
            dict(zip(HEADERS[sheet], row, strict=True)) for row in dict(self.sheets).get(sheet, ())
        )


def write_workbook(
    period: Mapping[str, str], rows: Mapping[str, tuple[Mapping[str, str], ...]] | None = None
) -> bytes:
    """One common template/current/sample codec; caller supplies scoped data."""
    if rows and set(rows) - (set(HEADERS) - {"Period"}):
        raise ValueError("unknown data sheet or duplicate Period input")
    workbook = Workbook()
    guide = workbook.active
    guide.title = "Guide"
    for message in (
        "قرارداد اکسل نسخه‌دار Aram؛ مبالغ دقیق به ریال و همه کدها به صورت متن هستند.",
        "قالب خالی و نمونه مصنوعی مدرک مالی نیستند؛ قبل از ثبت پیش‌نمایش را بررسی کنید.",
        "keep دفتر قبلی را حفظ می‌کند؛ replace باید دفتر معتبر داشته باشد و منبع تازه می‌سازد.",
        "حذف فقط با op=delete و شناسه صریح است؛ ردیف حذف‌شده از فایل، حذف از برنامه نیست.",
        "شناسه و نسخه را تغییر ندهید؛ برای افزودن از شناسه موقت temp: استفاده کنید.",
        "شماره و عنوان یادداشت و زیریادداشت، صورت و بخش ستون‌های جدا هستند.",
        "فرمول‌ها متن دستور زبان امن برنامه‌اند، نه فرمول Excel؛ bindings_json قابل اعتماد نیست.",
        "نسخه قدیمی یا دوره اشتباه رد می‌شود؛ فایل جدید همان دوره را دانلود کنید.",
        "Ledger.account_code کد کامل نگاشت است؛ general_code و subsidiary_code اجزای جدا هستند و سازگاری در پیش‌نمایش بررسی می‌شود.",
    ):
        guide.append([message])
    data = {**(rows or {}), "Period": (period,)}
    for name, headers in HEADERS.items():
        sheet = workbook.create_sheet(name)
        sheet.append(headers)
        for record in data.get(name, ()):
            if set(record) - set(headers):
                raise ValueError(f"unknown {name} columns")
            values = [record.get(header, "") for header in headers]
            # openpyxl truncates strings during assignment, before cell inspection.
            for value in values:
                if not isinstance(value, str):
                    raise ValueError("workbook values must be exact text")
                if len(value) > 32767:
                    raise ValueError("cell text exceeds Excel limit")
            sheet.append(values)
        # Force text even for strings beginning '=': never generate a formula.
        for cells in sheet.iter_rows():
            for cell in cells:
                if cell.value is not None and not isinstance(cell.value, str):
                    raise ValueError("workbook values must be exact text")
                cell.data_type = "s"
                cell.number_format = "@"
        sheet.freeze_panes = "A2"
    for sheet in workbook:
        sheet.sheet_view.rightToLeft = True
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def read_workbook(content: bytes) -> WorkbookData:
    errors: list[CellError] = []
    parsed: list[tuple[str, tuple[tuple[str, ...], ...]]] = []
    locations: list[tuple[str, tuple[int, ...]]] = []
    new_ids: set[str] = set()

    def error(sheet: str, row: int, column: str, code: str, message: str) -> None:
        errors.append(CellError(sheet, row, column, code, message))

    if len(content) > MAX_BYTES:
        return WorkbookData(
            (), (CellError("Period", 0, "", "file_size", "حجم فایل بیش از حد مجاز است"),)
        )
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 256 or sum(item.file_size for item in entries) > MAX_EXPANDED:
                raise ValueError("expanded file too large")
            if len({item.filename for item in entries}) != len(entries):
                raise ValueError("duplicate archive paths")
            for entry in entries:
                if entry.filename.endswith((".xml", ".rels")):
                    xml = archive.read(entry)
                    if b"\x00" in xml or b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
                        raise ValueError("XML entities forbidden")
                    if entry.filename.endswith(".rels"):
                        relationships = fromstring(xml)
                        if any(
                            node.get("TargetMode", "").lower() == "external"
                            for node in relationships.iter()
                        ):
                            raise ValueError("external relationships forbidden")
            if any(
                "vbaproject" in item.filename.lower() or "externallinks/" in item.filename.lower()
                for item in entries
            ):
                raise ValueError("active workbook content")
        workbook = load_workbook(
            BytesIO(content), read_only=True, data_only=False, keep_links=False
        )
    except (
        BadZipFile,
        InvalidFileException,
        OSError,
        ValueError,
        LookupError,
        SyntaxError,
        RuntimeError,
        TypeError,
    ):
        return WorkbookData(
            (),
            (
                CellError(
                    "Period",
                    0,
                    "",
                    "invalid_xlsx",
                    "فایل XLSX معتبر و بدون ماکرو یا پیوند خارجی لازم است",
                ),
            ),
        )
    try:
        if set(workbook.sheetnames) != set(SHEETS):
            error("Period", 1, "", "sheets", "شیت‌های قرارداد کامل نیستند یا شیت ناشناخته وجود دارد")
        for name, headers in HEADERS.items():
            if name not in workbook:
                continue
            sheet = workbook[name]
            # Never trust a forged small dimension to hide trailing operations.
            sheet.reset_dimensions()
            if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > len(headers):
                error(name, 1, "", "dimensions", "تعداد ردیف یا ستون بیش از قرارداد است")
                continue
            iterator = sheet.iter_rows()
            actual = tuple(cell.value for cell in next(iterator, ()))
            if actual != headers:
                mismatch = next(
                    (
                        header
                        for index, header in enumerate(headers)
                        if index >= len(actual) or actual[index] != header
                    ),
                    headers[-1],
                )
                error(
                    name,
                    1,
                    mismatch,
                    "headers",
                    "عنوان و ترتیب ستون‌ها باید دقیقاً مطابق قرارداد باشد",
                )
                continue
            result: list[tuple[str, ...]] = []
            row_locations: list[int] = []
            seen: set[str] = set()
            for row_number, cells in enumerate(iterator, 2):
                if row_number > MAX_ROWS + 1:
                    error(
                        name, row_number, headers[0], "dimensions", "تعداد ردیف بیش از قرارداد است"
                    )
                    break
                if not any(cell.value is not None for cell in cells):
                    continue
                values = []
                if len(cells) > len(headers):
                    error(
                        name, row_number, headers[-1], "dimensions", "ستون داده خارج از قرارداد است"
                    )
                for index, header in enumerate(headers):
                    cell = cells[index] if index < len(cells) else None
                    value = cell.value if cell is not None else None
                    if cell is not None and cell.data_type == "f":
                        error(
                            name,
                            row_number,
                            header,
                            "excel_formula",
                            "فرمول Excel در داده مجاز نیست؛ متن دستور برنامه را وارد کنید",
                        )
                    elif value is not None and not isinstance(value, str):
                        error(
                            name,
                            row_number,
                            header,
                            "text_required",
                            "مقدار باید متن باشد تا دقت و صفر ابتدای کد حفظ شود",
                        )
                    text = value if isinstance(value, str) else ""
                    if header in MONEY and text and not re.fullmatch(r"-?[0-9]+", text):
                        error(
                            name,
                            row_number,
                            header,
                            "integer_rial",
                            "مبلغ باید متن عدد صحیح ریال باشد؛ نه اعشار یا نماد علمی",
                        )
                    if header in {"configuration_patch_json", "bindings_json"} and text:
                        try:

                            def reject_constant(value: str) -> None:
                                raise ValueError("nonfinite JSON")

                            if not isinstance(
                                json.loads(text, parse_constant=reject_constant), dict
                            ):
                                raise ValueError("JSON object required")
                        except ValueError:
                            error(
                                name,
                                row_number,
                                header,
                                "json_object",
                                "متن JSON باید شیء معتبر با مقادیر متناهی باشد",
                            )
                    values.append(text)
                row = dict(zip(headers, values, strict=True))
                if name in {"Notes", "Mappings", "FormulaRows"}:
                    operation = row["op"]
                    key = (
                        row["subnote_id"] or row["note_id"]
                        if name == "Notes"
                        else row["mapping_id" if name == "Mappings" else "row_id"]
                    )
                    if operation not in OPERATIONS[name]:
                        error(
                            name,
                            row_number,
                            "op",
                            "operation",
                            "عملیات ناشناخته است؛ حذف فقط باید صریح باشد",
                        )
                    if not key or key in seen:
                        error(
                            name,
                            row_number,
                            "op",
                            "identity",
                            "شناسه لازم است و نباید دو عملیات برای یک شناسه وجود داشته باشد",
                        )
                    seen.add(key)
                    if operation == "add":
                        if key in new_ids:
                            error(
                                name,
                                row_number,
                                "op",
                                "temporary_duplicate",
                                "شناسه موقت باید در کل فایل یکتا باشد",
                            )
                        new_ids.add(key)
                        if not key.startswith("temp:") or not key[5:]:
                            error(
                                name,
                                row_number,
                                "op",
                                "temporary_id",
                                "افزودن به شناسه موقت temp: نیاز دارد",
                            )
                        if row["expected_revision"]:
                            error(
                                name,
                                row_number,
                                "expected_revision",
                                "new_revision",
                                "ردیف تازه نسخه قبلی ندارد",
                            )
                    elif not re.fullmatch(r"[1-9][0-9]*", row["expected_revision"]):
                        error(
                            name,
                            row_number,
                            "expected_revision",
                            "revision",
                            "نسخه مورد انتظار معتبر لازم است",
                        )
                result.append(tuple(values))
                row_locations.append(row_number)
            parsed.append((name, tuple(result)))
            locations.append((name, tuple(row_locations)))
        data = WorkbookData(tuple(parsed))
        periods = data.rows("Period")
        if len(periods) != 1:
            error("Period", 2, "", "period_count", "دقیقاً یک ردیف دوره لازم است")
        else:
            period = periods[0]
            for column in ("company_id", "year_id", "fiscal_year"):
                if not re.fullmatch(r"[1-9][0-9]*", period[column]):
                    error(
                        "Period",
                        2,
                        column,
                        "period_identity",
                        "شناسه و سال دوره باید متن عدد صحیح مثبت باشند",
                    )
            if not re.fullmatch(r"0|[1-9][0-9]*", period["base_revision"]):
                error("Period", 2, "base_revision", "base_revision", "نسخه مبنای معتبر لازم است")
            if period["base_revision"] != "0" and not re.fullmatch(
                r"[a-f0-9]{64}", period["base_digest"]
            ):
                error(
                    "Period", 2, "base_digest", "base_digest", "شناسه محتوای نسخه مبنا معتبر نیست"
                )
            if not re.fullmatch(r"[a-f0-9]{64}", period["source_fingerprint"]):
                error(
                    "Period",
                    2,
                    "source_fingerprint",
                    "fingerprint",
                    "اثر انگشت ورودی‌های دوره معتبر نیست",
                )
            try:
                if str(UUID(period["file_id"])) != period["file_id"]:
                    raise ValueError("noncanonical file id")
            except ValueError:
                error("Period", 2, "file_id", "file_id", "شناسه یکتای فایل معتبر نیست")
            if period["numbering_policy"] not in {"preserve", "renumber"}:
                error(
                    "Period",
                    2,
                    "numbering_policy",
                    "numbering_policy",
                    "سیاست شماره‌گذاری باید صریح انتخاب شود",
                )
            if period["export_kind"] not in {"blank", "synthetic", "current"}:
                error(
                    "Period",
                    2,
                    "export_kind",
                    "export_kind",
                    "نوع فایل باید قالب خالی، نمونه مصنوعی یا خروجی دوره باشد",
                )
            if period["contract_version"] != VERSION:
                error(
                    "Period",
                    2,
                    "contract_version",
                    "version",
                    "نسخه قرارداد پشتیبانی نمی‌شود؛ قالب جدید دانلود کنید",
                )
            if period["ledger_mode"] not in {"keep", "replace"}:
                error(
                    "Period", 2, "ledger_mode", "ledger_mode", "حالت دفتر باید keep یا replace باشد"
                )
            if period["ledger_mode"] == "replace" and not data.rows("Ledger"):
                error(
                    "Ledger",
                    2,
                    "account_code",
                    "empty_replace",
                    "جایگزینی دفتر به ردیف معتبر نیاز دارد",
                )
            if period["ledger_mode"] == "keep" and data.rows("Ledger"):
                error(
                    "Ledger",
                    2,
                    "account_code",
                    "keep_with_rows",
                    "برای ورود ردیف دفتر، replace را صریح انتخاب کنید",
                )
            for row_number, record in zip(
                dict(locations).get("Ledger", ()), data.rows("Ledger"), strict=True
            ):
                if record["fiscal_year"] != period["fiscal_year"]:
                    error(
                        "Ledger",
                        row_number,
                        "fiscal_year",
                        "wrong_year",
                        "سال دفتر با دوره فایل یکسان نیست",
                    )
        return WorkbookData(tuple(parsed), tuple(errors), tuple(locations))
    except (ValueError, LookupError, SyntaxError, BadZipFile, OSError, RuntimeError, TypeError):
        return WorkbookData(
            (), (CellError("Period", 0, "", "invalid_xlsx", "ساختار داخلی فایل XLSX معتبر نیست"),)
        )
    finally:
        workbook.close()
