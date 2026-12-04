"""Parse the four official statements into comparable figures (R3, booklet 2.1).

The official workbook is not uniform: BS/IS are note lists, EQ is a matrix of
components x movements, and CF mixes note references with a raw account code.
Each parser returns keyed figures plus the provenance (sheet, row, column) so
every comparison can be traced back to the exact official cell.

Amounts are **million rial** as presented; the source ledger is exact rial, so the
comparison converts once, at the edge (ADR-012 half-up rounding).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

STATEMENT_SHEETS = {
    "BS": "وضعيت مالي",
    "IS": "سودوزيان",
    "EQ": "حقوق مالكانه",
    "CF": "جريان هاي نقدي",
}
_NOTE_RE = re.compile(r"^\d+(?:-\d+)?$")
# A CF row may cite a bare account code instead of a note (e.g. the FX line).
_ACCOUNT_CODE_RE = re.compile(r"^\d{5,}$")


@dataclass(frozen=True)
class OfficialFigure:
    """One official figure, in million rial, with its cell provenance."""

    statement: str
    key: str
    amount: Decimal
    sheet: str
    row: int
    column: int
    kind: str = "note"  # "note" | "account_code" | "equity_component"
    label: str = ""


def _year_column(rows: list[tuple[Any, ...]], year: int, default: int) -> int:
    """Locate the column headed by the year, never a fixed index.

    The search is anchored on the header row (the one carrying the note-column
    caption): a title row such as «به تاریخ 29 اسفند 1404» also contains the year
    and would otherwise win, pointing at column 0.
    """
    for row in rows[:12]:
        texts = [str(c).strip() if c is not None else "" for c in row]
        if not any("ادداشت" in t for t in texts):
            continue
        for i, text in enumerate(texts):
            if str(year) in text:
                return i
    return default


def _note_in(row: tuple[Any, ...], columns: tuple[int, ...]) -> str | None:
    for i in columns:
        if i < len(row) and row[i] is not None:
            text = str(row[i]).strip()
            if _NOTE_RE.fullmatch(text):
                return text
    return None


def _sheet_rows(path: str | Path | bytes | bytes, sheet: str) -> list[tuple[Any, ...]]:
    source = BytesIO(path) if isinstance(path, bytes) else path
    wb = load_workbook(source, read_only=True, data_only=True, keep_links=False)
    try:
        if sheet not in wb.sheetnames:
            return []
        return list(wb[sheet].iter_rows(values_only=True))
    finally:
        wb.close()


def parse_note_statement(
    path: str | Path | bytes, statement: str, year: int
) -> list[OfficialFigure]:
    """BS / IS / CF: one figure per note reference (CF also cites account codes)."""
    sheet = STATEMENT_SHEETS[statement]
    rows = _sheet_rows(path, sheet)
    if not rows:
        return []
    default_col = 4 if statement == "CF" else 5
    amount_col = _year_column(rows, year, default_col)
    note_cols = (2, 3)
    figures: list[OfficialFigure] = []
    for row_no, row in enumerate(rows, start=1):
        # An account code is checked first: "46268" also matches the note regex,
        # but it is a ledger account (the FX line), not a note (booklet 2.1 R3).
        key, kind = None, "note"
        if statement == "CF":
            for i in note_cols:
                if i < len(row) and row[i] is not None:
                    text = str(row[i]).strip()
                    if _ACCOUNT_CODE_RE.fullmatch(text):
                        key, kind = text, "account_code"
                        break
        if key is None:
            key = _note_in(row, note_cols)
        if key is None or amount_col >= len(row):
            continue
        value = row[amount_col]
        if not isinstance(value, (int, float)):
            continue
        label = str(row[1])[:80] if len(row) > 1 and row[1] is not None else ""
        figures.append(
            OfficialFigure(
                statement=statement,
                key=key,
                amount=Decimal(str(value)),
                sheet=sheet,
                row=row_no,
                column=amount_col,
                kind=kind,
                label=label,
            )
        )
    return figures


def parse_equity_matrix(path: str | Path | bytes, year: int) -> list[OfficialFigure]:
    """EQ: components are columns, movements are rows (opening / changes / closing).

    The official equity statement has no note numbers at all, which is why the
    old note-list parser returned nothing for it. Each component column yields
    three figures keyed ``<component>:opening|changes|closing``.
    """
    sheet = STATEMENT_SHEETS["EQ"]
    rows = _sheet_rows(path, sheet)
    if not rows:
        return []
    header_row = None
    components: dict[int, str] = {}
    for row_no, row in enumerate(rows[:12], start=1):
        found = {
            i: str(v).strip()
            for i, v in enumerate(row)
            if v is not None and str(v).strip() and i >= 3
        }
        if len(found) >= 3 and any("سرمایه" in v for v in found.values()):
            header_row, components = row_no, found
            break
    if header_row is None:
        return []

    opening_row = closing_row = None
    prior_closing_row = None
    for row_no, row in enumerate(rows, start=1):
        text = str(row[0]).strip() if row and row[0] is not None else ""
        if not text:
            continue
        if text.startswith("مانده تجدید ارایه شده"):
            opening_row = row_no
        elif text.startswith("مانده در") and str(year) in text.replace("/", ""):
            closing_row = row_no
        elif text.startswith("مانده در") and str(year - 1) in text.replace("/", ""):
            prior_closing_row = row_no
    if opening_row is None or closing_row is None:
        return []

    def _values(row_no: int) -> dict[int, Decimal]:
        row = rows[row_no - 1]
        out: dict[int, Decimal] = {}
        for col in components:
            value = row[col] if col < len(row) else None
            if isinstance(value, (int, float)):
                out[col] = Decimal(str(value))
        return out

    opening = _values(opening_row)
    closing = _values(closing_row)
    figures: list[OfficialFigure] = []
    for col, name in components.items():
        if col not in opening or col not in closing:
            continue
        changes = closing[col] - opening[col]
        for suffix, amount, row_no in (
            ("opening", opening[col], opening_row),
            ("changes", changes, closing_row),
            ("closing", closing[col], closing_row),
        ):
            figures.append(
                OfficialFigure(
                    statement="EQ",
                    key=f"{name}:{suffix}",
                    amount=amount,
                    sheet=sheet,
                    row=row_no,
                    column=col,
                    kind="equity_component",
                    label=name,
                )
            )
    if prior_closing_row is not None:
        for col, amount in _values(prior_closing_row).items():
            figures.append(
                OfficialFigure(
                    statement="EQ",
                    key=f"{components[col]}:prior_closing",
                    amount=amount,
                    sheet=sheet,
                    row=prior_closing_row,
                    column=col,
                    kind="equity_component",
                    label=components[col],
                )
            )
    return figures


def parse_official(path: str | Path | bytes, year: int) -> list[OfficialFigure]:
    """All four official statements, each with the parser its layout needs."""
    figures: list[OfficialFigure] = []
    for statement in ("BS", "IS", "CF"):
        figures.extend(parse_note_statement(path, statement, year))
    figures.extend(parse_equity_matrix(path, year))
    return figures


__all__ = [
    "OfficialFigure",
    "STATEMENT_SHEETS",
    "parse_equity_matrix",
    "parse_note_statement",
    "parse_official",
]
