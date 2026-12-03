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
from decimal import Decimal
from io import BytesIO
from typing import Any, cast

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.domain.money import round_half_up
from aram_backend.models import (
    FinancialStatement,
    FiscalYear,
    StatementLine,
    StatementType,
)
from aram_backend.services.note_engine import evaluate_year_notes
from aram_backend.services.statement_build import (
    ALL_STATEMENTS,
    STATEMENT_LABELS_FA,
    drill_down,
)

_MILLION = Decimal(1_000_000)
_RTL = Alignment(horizontal="right", readingOrder=2)


class StatementExportError(ValueError):
    """Raised when statements cannot be exported safely."""


def _latest_statement(
    session: Session, year_id: int, stype: StatementType
) -> FinancialStatement | None:
    version = session.scalar(
        select(func.max(FinancialStatement.version)).where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == stype,
        )
    )
    if version is None:
        return None
    return session.scalar(
        select(FinancialStatement).where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == stype,
            FinancialStatement.version == version,
        )
    )


def _ordered_lines(session: Session, statement_id: int) -> list[StatementLine]:
    return list(
        session.scalars(
            select(StatementLine)
            .where(StatementLine.statement_id == statement_id)
            .order_by(StatementLine.line_order)
        ).all()
    )


def _million(rial: Decimal | None) -> int | None:
    if rial is None:
        return None
    return int(round_half_up(rial / _MILLION, 0))


def collect_export(session: Session, year_id: int) -> dict[str, Any]:
    """Assemble the full export payload (statements + notes + lineage)."""
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise StatementExportError(f"fiscal year {year_id} does not exist")

    statements: list[dict[str, Any]] = []
    lineage: list[dict[str, Any]] = []
    for code in ALL_STATEMENTS:
        statement = _latest_statement(session, year_id, StatementType(code))
        if statement is None:
            continue
        lines = _ordered_lines(session, statement.id)
        line_payload = []
        for line in lines:
            line_payload.append(
                {
                    "line_order": line.line_order,
                    "label": line.line_label,
                    "mapped_total_rial": str(line.mapped_total)
                    if line.mapped_total is not None
                    else None,
                    "mapped_total_million": _million(line.mapped_total),
                    "target_note_id": line.target_note_id,
                }
            )
            detail = drill_down(session, line.id)
            note = detail.get("note")
            note_number = note.get("note_number") if isinstance(note, dict) else None
            for acc in cast(list[Any], detail.get("accounts", [])):
                if not isinstance(acc, dict):
                    continue
                source = acc.get("source", {})
                lineage.append(
                    {
                        "statement": code,
                        "line_label": line.line_label,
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
        statements.append(
            {
                "type": code,
                "label_fa": STATEMENT_LABELS_FA.get(code, code),
                "version": statement.version,
                "lines": line_payload,
            }
        )

    notes = evaluate_year_notes(session, year_id)
    return {
        "year": year.year,
        "year_id": year_id,
        "company": year.company.name if year.company else "",
        "status": year.status.value,
        "generated_at": datetime.now(UTC).isoformat(),
        "statements": statements,
        "notes": notes,
        "lineage": lineage,
    }


def export_statements_json(session: Session, year_id: int) -> dict[str, Any]:
    return collect_export(session, year_id)


def _style_header(ws: Any, ncols: int) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = Font(bold=True)
        cell.alignment = _RTL
    ws.freeze_panes = "A2"
    ws.sheet_view.rightToLeft = True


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
        ws.append(["line_order", "label", "mapped_total_rial", "mapped_total_million"])
        for line in st["lines"]:
            ws.append(
                [
                    line["line_order"],
                    line["label"],
                    line["mapped_total_rial"],
                    line["mapped_total_million"],
                ]
            )
        _style_header(ws, 4)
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


def export_statements_json_bytes(session: Session, year_id: int) -> bytes:
    return json.dumps(
        export_statements_json(session, year_id), ensure_ascii=False, indent=2
    ).encode("utf-8")


__all__ = [
    "collect_export",
    "export_statements_json",
    "export_statements_json_bytes",
    "export_statements_workbook",
    "StatementExportError",
]
