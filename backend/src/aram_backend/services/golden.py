"""Golden comparison against official statements (Phase 4, ADR-021, OD-08).

The canonical ledger embeds the authoritative mapping (column 0 = note number)
and the statement balance in rial (column 25). Summing by note and rounding to
million rial (half-up, ADR-012) reproduces the official balance sheet exactly.
Every non-match is surfaced as a discrepancy, never silently corrected (P-01).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from aram_backend.domain.money import round_half_up

STATEMENT_SHEETS = {
    "BS": "وضعيت مالي",
    "IS": "سودوزيان",
    "EQ": "حقوق مالكانه",
    "CF": "جريان هاي نقدي",
}
_MILLION = Decimal(1_000_000)
_NOTE_RE = re.compile(r"^\d+(?:-\d+)?$")
_UNMAPPED = {"", "-", "#N/A", "None"}


@dataclass(frozen=True)
class NoteComparison:
    statement: str
    note: str
    source_rial: str
    source_million_rounded: int
    official_million: int
    delta: int
    match: bool


def aggregate_source_by_note(source_path: str | Path, year: int) -> dict[str, Decimal]:
    """Sum the source statement balance by note number, locating columns by header.

    Column positions differ between ledger vintages (e.g. 1403 vs 1404), so the
    note / year / statement-balance columns are resolved by header name, never by
    a fixed index. This keeps the comparison generic across source layouts.
    """
    wb = load_workbook(source_path, read_only=True, data_only=True, keep_links=False)
    try:
        ws = wb["Source"]
        rows = ws.iter_rows(values_only=True)
        next(rows)  # title row
        header = next(rows)
        idx = {str(h).strip(): i for i, h in enumerate(header) if h is not None}
        note_i = idx.get("یادداشت کل")
        year_i = idx.get("year")
        balance_i = idx.get("مانده صورت مالی")
        if note_i is None or year_i is None or balance_i is None:
            raise ValueError("source ledger missing note/year/statement-balance headers")
        sums: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
        for vals in rows:
            if not any(v is not None for v in vals):
                continue
            if str(vals[year_i]) != str(year):
                continue
            note = str(vals[note_i]).strip() if vals[note_i] is not None else ""
            if note in _UNMAPPED:
                continue
            balance = vals[balance_i]
            if balance is None:
                continue
            sums[note] += Decimal(str(balance))
        return dict(sums)
    finally:
        wb.close()


def read_official_notes(official_path: str | Path, sheet: str, year: int) -> dict[str, int]:
    """Extract note -> amount (million rial) from an official statement sheet."""
    wb = load_workbook(official_path, read_only=True, data_only=True, keep_links=False)
    try:
        if sheet not in wb.sheetnames:
            return {}
        rows = list(wb[sheet].iter_rows(values_only=True))
        amount_col = 5
        for row in rows[:10]:
            for i, cell in enumerate(row):
                if cell is not None and str(year) in str(cell):
                    amount_col = i
                    break
        notes: dict[str, int] = {}
        for row in rows:
            note = None
            for i in (2, 3):
                if i < len(row) and row[i] is not None and _NOTE_RE.fullmatch(str(row[i]).strip()):
                    note = str(row[i]).strip()
                    break
            if (
                note is not None
                and amount_col < len(row)
                and isinstance(row[amount_col], (int, float))
            ):
                notes[note] = int(row[amount_col])
        return notes
    finally:
        wb.close()


def compare_year(
    source_path: str | Path, official_path: str | Path, year: int
) -> list[NoteComparison]:
    source = aggregate_source_by_note(source_path, year)
    comparisons: list[NoteComparison] = []
    for statement, sheet in STATEMENT_SHEETS.items():
        official = read_official_notes(official_path, sheet, year)
        for note, official_million in sorted(official.items()):
            src_rial = source.get(note, Decimal(0))
            rounded = int(round_half_up(src_rial / _MILLION, 0))
            delta = rounded - official_million
            comparisons.append(
                NoteComparison(
                    statement=statement,
                    note=note,
                    source_rial=str(src_rial),
                    source_million_rounded=rounded,
                    official_million=official_million,
                    delta=delta,
                    match=delta == 0,
                )
            )
    return comparisons


def write_discrepancies(comparisons: list[NoteComparison], out_path: str | Path) -> dict[str, int]:
    discrepancies = [asdict(c) for c in comparisons if not c.match]
    matched = sum(1 for c in comparisons if c.match)
    summary: dict[str, int] = {
        "total": len(comparisons),
        "matched": matched,
        "discrepancies": len(discrepancies),
    }
    payload: dict[str, object] = {"summary": summary, "discrepancies": discrepancies}
    Path(out_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


__all__ = [
    "aggregate_source_by_note",
    "read_official_notes",
    "compare_year",
    "write_discrepancies",
    "NoteComparison",
    "STATEMENT_SHEETS",
]
