"""Reviewable statement outputs (Phase 6, booklet §15).

Exports the persisted, audited statements (BS/IS/CF/EQ) plus evaluated notes and
a full source-lineage register as a governed XLSX workbook and as structured
JSON. Every figure is the exact integer-rial ``mapped_total`` from the latest
statement version; a million-rial display column (half-up, ADR-012) is added for
readability only and never replaces the exact rial. The lineage sheet traces each
statement line to its source file/SHA-256/sheet/row (D2/D3), so the output is
independently auditable. No new dependency: openpyxl is already required.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO
from typing import Any, cast

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from aram_backend.models import FiscalYear
from aram_backend.services.note_engine import evaluate_year_notes
from aram_backend.services.statement_build import drill_down
from aram_backend.services.statement_presentation import (
    collect_statement_presentation,
    period_display,
    period_reference,
    presentation_rows,
)

_RTL = Alignment(horizontal="right", readingOrder=2)
# Bundled offline print font (SIL OFL 1.1, shipped in assets/fonts); named on every
# print sheet so a Word/Excel reader can use it without any network download.
PRINT_FONT = "Vazirmatn"


class StatementExportError(ValueError):
    """Raised when statements cannot be exported safely."""


def collect_export(session: Session, year_id: int) -> dict[str, Any]:
    """Shared persisted-period statements, evaluated notes and current lineage."""
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise StatementExportError(f"fiscal year {year_id} does not exist")
    statements = collect_statement_presentation(session, year_id)
    lineage: list[dict[str, Any]] = []
    for statement in statements:
        for line in statement["lines"]:
            detail = drill_down(session, line["id"])
            note = detail.get("note")
            note_number = note.get("note_number") if isinstance(note, dict) else None
            for acc in cast(list[Any], detail.get("accounts", [])):
                if not isinstance(acc, dict):
                    continue
                source = acc.get("source", {})
                lineage.append(
                    {
                        "statement": statement["type"],
                        "line_label": line["label"],
                        "note_number": note_number,
                        "account_full_code": acc.get("account_full_code"),
                        "account_name": acc.get("account_name"),
                        "effective_balance_rial": acc.get("effective_balance"),
                        "filename": source.get("filename"),
                        "file_hash": source.get("file_hash"),
                        "sheet": source.get("sheet"),
                        "source_row": source.get("row"),
                    }
                )
    return {
        "year": year.year,
        "year_id": year_id,
        "company": year.company.name if year.company else "",
        "status": year.status.value,
        "generated_at": datetime.now(UTC).isoformat(),
        "statements": statements,
        "notes": evaluate_year_notes(session, year_id),
        "lineage": lineage,
    }


def export_statements_json(session: Session, year_id: int) -> dict[str, Any]:
    return collect_export(session, year_id)


def _style_header(ws: Any, ncols: int) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = Font(bold=True, name=PRINT_FONT)
        cell.alignment = _RTL
    ws.freeze_panes = "A2"
    ws.sheet_view.rightToLeft = True


def _apply_print_font(ws: Any) -> None:
    """Name the bundled print font on every populated cell (offline RTL)."""
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            current = cell.font
            cell.font = Font(
                name=PRINT_FONT,
                bold=current.bold,
                italic=current.italic,
                size=current.size,
            )


def _letterhead(ws: Any, company: str, title: str, year: Any) -> None:
    """Write the company letterhead block above a print sheet's table (B1-12)."""
    ws.insert_rows(1, amount=3)
    header = ws.cell(row=1, column=1, value=company)
    header.font = Font(bold=True, size=14, name=PRINT_FONT)
    header.alignment = _RTL
    sub = ws.cell(row=2, column=1, value=f"{title} — سال {year}")
    sub.font = Font(bold=True, size=11, name=PRINT_FONT)
    sub.alignment = _RTL
    ws.freeze_panes = "A5"


def _autosize(ws: Any) -> None:
    for col in ws.columns:
        width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 10), 60)


def export_statements_workbook(session: Session, year_id: int) -> bytes:
    payload = collect_export(session, year_id)
    wb = Workbook()

    summary = wb.active
    summary.title = "Summary"
    summary.append(["field", "value"])
    summary.append(["year", payload["year"]])
    summary.append(["company", payload["company"]])
    summary.append(["status", payload["status"]])
    summary.append(["generated_at", payload["generated_at"]])
    for st in payload["statements"]:
        summary.append([f"{st['type']} version", st["version"]])
    summary.append(["lineage rows", len(payload["lineage"])])
    _style_header(summary, 2)
    _autosize(summary)

    for st in payload["statements"]:
        ws = wb.create_sheet(title=st["type"])
        ws.append(
            [
                "line_order",
                "label",
                "mapped_total_rial",
                "mapped_total_million",
                "comparative_rial",
                "comparative_million",
                "current_year",
                "comparative_year",
                "basis",
                "comparative_status",
                "comparative_statement_id",
                "comparative_version",
                "comparative_line_id",
                "current_status",
                "current_statement_id",
                "current_version",
                "current_line_id",
            ]
        )
        for line in presentation_rows(st):
            periods = line.get("periods", {})
            current = periods.get("current", {})
            prior = periods.get("comparative", {})
            source = prior.get("provenance") or {}
            current_source = current.get("provenance") or {}
            ws.append(
                [
                    line["line_order"],
                    line["label"],
                    line["mapped_total_rial"],
                    line["mapped_total_million"],
                    prior.get("value_rial"),
                    prior.get("value_million"),
                    current.get("year"),
                    prior.get("year"),
                    prior.get("basis"),
                    prior.get("status"),
                    source.get("statement_id"),
                    source.get("statement_version"),
                    source.get("line_id"),
                    current.get("status"),
                    current_source.get("statement_id"),
                    current_source.get("statement_version"),
                    current_source.get("line_id"),
                ]
            )
        _style_header(ws, 17)
        _autosize(ws)

    for note in payload["notes"]:
        number = str(note.get("note_number", ""))
        title = f"Note {number}"[:31]
        ws = wb.create_sheet(title=title)
        ws.append(["row_order", "label", "formula", "value_rial", "accounts_referenced"])
        for row in note.get("rows", []):
            ws.append(
                [
                    row.get("row_order"),
                    row.get("label"),
                    row.get("formula"),
                    row.get("value"),
                    ", ".join(row.get("accounts_referenced", [])),
                ]
            )
        _style_header(ws, 5)
        _autosize(ws)

    lineage_ws = wb.create_sheet(title="Lineage")
    headers = [
        "statement",
        "line_label",
        "note_number",
        "account_full_code",
        "account_name",
        "effective_balance_rial",
        "filename",
        "file_hash",
        "sheet",
        "source_row",
    ]
    lineage_ws.append(headers)
    for row in payload["lineage"]:
        lineage_ws.append([row.get(h) for h in headers])
    _style_header(lineage_ws, len(headers))
    _autosize(lineage_ws)

    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def export_statements_word_ready(session: Session, year_id: int) -> bytes:
    """Print-template workbook: letterhead, RTL sheets, bundled Vazirmatn (B1-12/Q8).

    Differs from the operational workbook only in presentation: one sheet per
    statement with a company letterhead block, every figure in million rial with
    thousands separators, right-to-left sheet views, and the bundled offline font
    named on every cell. The exact integer-rial figures remain available through
    the JSON export and the operational workbook.
    """
    payload = collect_export(session, year_id)
    company = str(payload.get("company", ""))
    year = payload.get("year", "")
    wb = Workbook()

    summary = wb.active
    summary.title = "Summary"
    summary.append(["field", "value"])
    summary.append(["year", year])
    summary.append(["company", company])
    summary.append(["status", payload["status"]])
    summary.append(["generated_at", payload["generated_at"]])
    _style_header(summary, 2)
    summary.sheet_view.rightToLeft = True

    for st in payload["statements"]:
        ws = wb.create_sheet(title=st["type"])
        ws.append(
            [
                "label",
                "million_rial",
                "مقایسه‌ای (میلیون ریال)",
                "سال جاری",
                "سال مقایسه‌ای",
                "مبنا",
                "وضعیت منبع مقایسه‌ای",
                "منشأ جاری",
                "منشأ مقایسه‌ای",
            ]
        )
        for line in presentation_rows(st):
            periods = line.get("periods", {})
            current, prior = periods.get("current", {}), periods.get("comparative", {})
            ws.append(
                [
                    line["label"],
                    line["mapped_total_million"],
                    prior.get("value_million")
                    if prior.get("status") == "available"
                    else period_display(prior),
                    current.get("year"),
                    prior.get("year"),
                    "صورت ساخته‌شده؛ بدون ادعای تجدید ارائه",
                    prior.get("status"),
                    period_reference(current),
                    period_reference(prior),
                ]
            )
        _style_header(ws, 9)
        for row in ws.iter_rows(min_row=2, min_col=2, max_col=3):
            for cell in row:
                cell.number_format = "#,##0"
                cell.alignment = _RTL
        _letterhead(ws, company, str(st.get("label_fa", st["type"])), year)
        _apply_print_font(ws)
        _autosize(ws)

    for note in payload["notes"]:
        number = str(note.get("note_number", ""))
        ws = wb.create_sheet(title=f"Note {number}"[:31])
        ws.append(["label", "value_rial"])
        for row in note.get("rows", []):
            ws.append([row.get("label"), row.get("value")])
        _style_header(ws, 2)
        _letterhead(ws, company, f"یادداشت {number}", year)
        _apply_print_font(ws)
        _autosize(ws)

    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def export_statements_json_bytes(session: Session, year_id: int) -> bytes:
    return json.dumps(
        export_statements_json(session, year_id), ensure_ascii=False, indent=2
    ).encode("utf-8")


__all__ = [
    "collect_export",
    "export_statements_json",
    "export_statements_json_bytes",
    "export_statements_word_ready",
    "export_statements_workbook",
    "PRINT_FONT",
    "StatementExportError",
]
