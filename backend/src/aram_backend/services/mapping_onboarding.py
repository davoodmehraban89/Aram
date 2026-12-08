"""Independent mapping onboarding; legacy tolerant importer is unchanged."""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.normalization import normalize_code
from aram_backend.models import FiscalYear, LedgerBalance, MappingRule, NoteDefinition

HEADERS = (
    "account_code",
    "account_name",
    "target_note_number",
    "statement",
    "section",
    "mapping_type",
    "note_title",
)
HELP = (
    ("account_code", "کد کامل حساب به صورت متن؛ صفر ابتدای کد را حفظ کنید"),
    ("account_name", "نام حساب؛ صرفاً برای خوانایی"),
    ("target_note_number", "شماره یادداشت مقصد؛ یادداشت موجود باید صورت و بخش یکسان داشته باشد"),
    ("statement", "نوع صورت: BS ترازنامه، IS سود و زیان، CF جریان نقد، EQ حقوق مالکانه"),
    ("section", "بخش: برای نمونه Assets، Equity، Revenue یا Expenses؛ متناسب با صورت انتخاب کنید"),
    ("mapping_type", "نوع نگاشت: closing، opening، debit یا credit"),
    ("note_title", "عنوان یادداشت جدید؛ برای یادداشت موجود باید با عنوان ذخیره‌شده برابر باشد"),
)


def mapping_workbook(year: FiscalYear, sample: bool) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Mappings"
    ws.append(HEADERS)
    if sample:
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[4]))
        fixture = json.loads((root / "packs/demo/desktop_trial.json").read_text(encoding="utf-8"))
        for note in fixture["notes"]:
            ws.append(
                [
                    note["account"],
                    note["title"],
                    note["number"],
                    note["statement"],
                    note["section"],
                    "closing",
                    note["title"],
                ]
            )
    guide = wb.create_sheet("Guide")
    guide.append(["نمونه صرفاً مصنوعی و آموزشی است؛ مدرک مالی واقعی نیست."])
    guide.append(
        [
            "ابتدا نمونه دفتر را از بخش دفتر دانلود و وارد کنید؛ سپس این نمونه نگاشت را پیش‌نمایش و ثبت کنید."
        ]
    )
    guide.append(
        [
            "این فایل فقط یادداشت/نگاشت جدید می‌افزاید؛ ویرایش یا حذف دسته‌ای هنوز در این مسیر پشتیبانی نمی‌شود."
        ]
    )
    guide.append(
        ["برای فایل قدیمی فاقد Period، دوره انتخابی ملاک است؛ پیش‌نمایش را با دقت بررسی کنید."]
    )
    for header, help_text in HELP:
        guide.append([header, help_text])
    period = wb.create_sheet("Period")
    period.append(["year_id", "fiscal_year"])
    period.append([year.id, year.year])
    for sheet in wb:
        sheet.sheet_view.rightToLeft = True
        sheet.freeze_panes = "A2"
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def preview_mappings(session: Session, year: FiscalYear, content: bytes) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []

    def error(sheet: str, row: int, column: str, message: str) -> None:
        errors.append({"sheet": sheet, "row": row, "column": column, "reason": message})

    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, InvalidFileException, OSError, ValueError) as exc:
        raise ValueError("فایل XLSX خوانا نیست") from exc
    try:
        if "Mappings" not in wb.sheetnames:
            raise ValueError("شیت Mappings موجود نیست")
        if "Period" in wb.sheetnames:
            period = list(wb["Period"].iter_rows(values_only=True))
            if (
                len(period) != 2
                or tuple(period[0]) != ("year_id", "fiscal_year")
                or tuple(period[1]) != (year.id, year.year)
            ):
                error("Period", 2, "year_id/fiscal_year", "دوره فایل با دوره انتخابی یکسان نیست")
        ws = wb["Mappings"]
        values = ws.iter_rows()
        first = next(values, ())
        names = [str(cell.value or "").strip() for cell in first]
        if len(names) != len(set(names)):
            raise ValueError("عنوان ستون تکراری است")
        index = {name: i for i, name in enumerate(names)}
        if set(HEADERS[:6]) - set(index):
            raise ValueError("ستون‌های اجباری نگاشت کامل نیستند")
        version = session.scalar(
            select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year.id)
        )
        accounts = set(
            session.scalars(
                select(LedgerBalance.account_full_code).where(
                    LedgerBalance.year_id == year.id, LedgerBalance.import_version == version
                )
            )
        )
        notes: dict[str, NoteDefinition] = {}
        for saved_note in session.scalars(
            select(NoteDefinition)
            .where(NoteDefinition.year_id == year.id)
            .order_by(NoteDefinition.version)
        ):
            notes[saved_note.note_number] = saved_note
        mappings: dict[str, list[MappingRule]] = {}
        for mapping in session.scalars(select(MappingRule).where(MappingRule.year_id == year.id)):
            mappings.setdefault(mapping.account_code, []).append(mapping)
        seen: set[str] = set()
        proposed: dict[str, tuple[str, str, str]] = {}
        for row_number, cells in enumerate(values, 2):
            if all(cell.value is None for cell in cells):
                continue
            start_errors = len(errors)

            data: dict[str, str] = {}
            for column in HEADERS:
                i = index.get(column)
                if i is None or i >= len(cells):
                    data[column] = ""
                    continue
                cell = cells[i]
                if cell.data_type == "f":
                    error(
                        "Mappings",
                        row_number,
                        column,
                        "فرمول Excel مجاز نیست؛ مقدار متنی وارد کنید",
                    )
                data[column] = str(cell.value).strip() if cell.value is not None else ""
            try:
                data["account_code"] = normalize_code(
                    data["account_code"], row=row_number, field="account_code"
                )
            except ValueError as exc:
                error("Mappings", row_number, "account_code", str(exc))
            code = data["account_code"]
            number = data["target_note_number"]
            title = data["note_title"] or number
            statement, section, kind = (
                data["statement"].upper(),
                data["section"],
                data["mapping_type"],
            )
            if code not in accounts:
                error(
                    "Mappings",
                    row_number,
                    "account_code",
                    "حساب در آخرین دفتر دوره نیست؛ ابتدا دفتر درست را وارد کنید",
                )
            if code in seen:
                error("Mappings", row_number, "account_code", "حساب در فایل تکراری است")
            seen.add(code)
            for column, value, limit in (
                ("target_note_number", number, 32),
                ("note_title", title, 512),
                ("section", section, 64),
                ("account_code", code, 64),
            ):
                if not value or len(value) > limit:
                    error(
                        "Mappings",
                        row_number,
                        column,
                        "مقدار الزامی است یا طول آن بیش از حد مجاز است",
                    )
            if statement not in {"BS", "IS", "CF", "EQ"}:
                error("Mappings", row_number, "statement", "نوع صورت مالی نامعتبر است")
            if kind not in {"closing", "opening", "debit", "credit"}:
                error("Mappings", row_number, "mapping_type", "نوع نگاشت نامعتبر است")
            metadata = (statement, section, title)
            if number in proposed and proposed[number] != metadata:
                error(
                    "Mappings",
                    row_number,
                    "target_note_number",
                    "مشخصات یک یادداشت در ردیف‌های فایل متناقض است",
                )
            proposed[number] = metadata
            note = notes.get(number)
            if note is not None:
                config = note.configuration_json or {}
                if (config.get("statement"), config.get("section")) != (statement, section) or (
                    data["note_title"] and note.title != title
                ):
                    error(
                        "Mappings",
                        row_number,
                        "target_note_number",
                        "مشخصات مقصد با یادداشت موجود متفاوت است؛ این مسیر فقط افزودن است",
                    )
            existing = mappings.get(code, [])
            same = (
                note is not None
                and len(existing) == 1
                and existing[0].target_note_id == note.id
                and existing[0].mapping_type == kind
            )
            if existing and not same:
                error(
                    "Mappings",
                    row_number,
                    "target_note_number",
                    "حساب نگاشت متفاوتی دارد؛ بازنویسی ضمنی مجاز نیست",
                )
            if len(errors) == start_errors:
                rows.append(
                    {
                        "row": row_number,
                        **data,
                        "note_title": title,
                        "statement": statement,
                        "action": "keep" if same else "add",
                    }
                )
        if not rows and not errors:
            error("Mappings", 2, "account_code", "فایل ردیف داده ندارد")
    finally:
        wb.close()
    return {
        "can_import": bool(rows) and not errors,
        "rows": rows[:20],
        "count": len(rows),
        "errors": errors,
        "_all_rows": rows,
    }


def import_mappings_strict(session: Session, year: FiscalYear, content: bytes) -> dict[str, Any]:
    plan = preview_mappings(session, year, content)
    if not plan["can_import"]:
        raise ValueError(json.dumps(plan["errors"], ensure_ascii=False))
    created = notes_created = 0
    for row in plan["_all_rows"]:
        if row["action"] == "keep":
            continue
        note = session.scalar(
            select(NoteDefinition)
            .where(
                NoteDefinition.year_id == year.id,
                NoteDefinition.note_number == row["target_note_number"],
            )
            .order_by(NoteDefinition.version.desc())
            .limit(1)
        )
        if note is None:
            note = NoteDefinition(
                year_id=year.id,
                note_number=row["target_note_number"],
                title=row["note_title"],
                configuration_json={"statement": row["statement"], "section": row["section"]},
            )
            session.add(note)
            session.flush()
            notes_created += 1
        session.add(
            MappingRule(
                year_id=year.id,
                rule_key=f"{row['account_code']}->{note.id}",
                account_code=row["account_code"],
                target_note_id=note.id,
                mapping_type=row["mapping_type"],
            )
        )
        created += 1
    session.flush()
    return {"created": created, "notes_created": notes_created, "errors": []}
