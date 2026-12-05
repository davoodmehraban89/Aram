#!/usr/bin/env python3
"""Golden extractor (booklet 3 §6, D1-02 / T1-01).

Read-only on ``data/official_statements/financial_<year>.xlsx``. Emits
``tests/golden/official_<year>.json``: every numeric cell of the four statement
sheets and the note sheets, with sheet name, cell address, row/column, value,
period (for statements), internal/printed note number, and a ``ref_error`` flag.

Design rules (booklet 3 §8):
- ``#REF!`` (and any Excel error string) is recorded as ``ref_error: true`` with
  ``value: null`` — NEVER as zero (rule 13).
- Sheet tabs are print pages, not note numbers; statement rows carry both the
  internal note id (col 2) and the printed note number (col 3) (K-4).
- Year columns are located by header text, never a fixed index.
- The output is deterministic and carries the SHA-256 of the source workbook so a
  golden file can be tied to the exact protected input.

This script is generic: it embeds no company name, account code, or heading.
Usage::

    python tools/golden_extract.py --year 1404
    python tools/golden_extract.py --all
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
OFFICIAL_DIR = ROOT / "data" / "official_statements"
OUT_DIR = ROOT / "tests" / "golden"

STATEMENT_SHEETS = {
    "BS": "وضعيت مالي",
    "IS": "سودوزيان",
    "EQ": "حقوق مالكانه",
    "CF": "جريان هاي نقدي",
}
_NOTE_RE = re.compile(r"^\d+(?:-\d+)?$")
_ERROR_STRINGS = {"#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!"}
_ZWNJ = "\u200c"


def normalize_label(text: Any) -> str:
    """Normalize a Persian label for stable comparison (display-only digits stay)."""
    if text is None:
        return ""
    s = str(text).replace(_ZWNJ, " ").replace("\u200f", "").replace("\u200e", "")
    s = s.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_error(value: Any) -> bool:
    return isinstance(value, str) and value.strip() in _ERROR_STRINGS


def is_numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def cell_address(sheet: str, row: int, col: int) -> str:
    """1-based row/column address, e.g. ``سودوزيان!R14C12``."""
    return f"{sheet}!R{row}C{col}"


def _year_columns(rows: list[tuple[Any, ...]]) -> dict[int, int]:
    """Map fiscal year -> column index from the statement header rows.

    Anchored on a row that carries the note caption («یادداشت») so a title row
    containing the year does not win. Returns {year: col_index}.
    """
    for row in rows[:12]:
        texts = [normalize_label(c) for c in row]
        if not any("ادداشت" in t for t in texts):
            continue
        cols: dict[int, int] = {}
        for i, text in enumerate(texts):
            m = re.search(r"\b(14\d{2})\b", text)
            if m:
                year = int(m.group(1))
                # First match wins: the main amount column ("سال 1404") precedes
                # the adjustment column (bare "1404"); the latter stays period=null.
                cols.setdefault(year, i)
        if cols:
            return cols
    return {}


def extract_statement(sheet: str, rows: list[tuple[Any, ...]]) -> list[dict]:
    """Extract numeric amount cells from a statement sheet.

    Each cell records the line label, internal note (col 2), printed note (col 3),
    the fiscal-year period it belongs to, value (million rial as presented), cell
    address, and ref_error. The adjustment column (no year header) is captured with
    period=null so reclassification columns (K-3) are not lost.
    """
    year_cols = _year_columns(rows)
    col_to_year = {c: y for y, c in year_cols.items()}
    cells: list[dict] = []
    for r_idx, row in enumerate(rows, start=1):
        label = normalize_label(row[1]) if len(row) > 1 else ""
        internal = row[2] if len(row) > 2 else None
        printed = row[3] if len(row) > 3 else None
        internal_s = str(internal).strip() if internal is not None else ""
        printed_s = str(printed).strip() if printed is not None else ""
        for c_idx, value in enumerate(row):
            if c_idx < 4:
                continue  # label / note columns
            if is_error(value):
                cells.append(
                    {
                        "label": label,
                        "internal_note": internal_s,
                        "printed_note": printed_s,
                        "period": col_to_year.get(c_idx),
                        "value": None,
                        "ref_error": True,
                        "cell": cell_address(sheet, r_idx, c_idx + 1),
                        "row": r_idx,
                        "col": c_idx + 1,
                    }
                )
            elif is_numeric(value):
                cells.append(
                    {
                        "label": label,
                        "internal_note": internal_s,
                        "printed_note": printed_s,
                        "period": col_to_year.get(c_idx),
                        "value": value,
                        "ref_error": False,
                        "cell": cell_address(sheet, r_idx, c_idx + 1),
                        "row": r_idx,
                        "col": c_idx + 1,
                    }
                )
    return cells


def extract_note_cells(sheet: str, rows: list[tuple[Any, ...]]) -> list[dict]:
    """Capture every numeric / error cell of a note sheet with its address.

    Note sheets are print pages holding one or more printed notes; the precise
    note/table mapping is pack data (B1-01). For the golden baseline we capture the
    raw numeric cells so the matrix denominator is complete and #REF! is visible.
    """
    cells: list[dict] = []
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, value in enumerate(row):
            if is_error(value):
                cells.append(
                    {
                        "sheet": sheet,
                        "cell": cell_address(sheet, r_idx, c_idx + 1),
                        "row": r_idx,
                        "col": c_idx + 1,
                        "value": None,
                        "ref_error": True,
                    }
                )
            elif is_numeric(value):
                cells.append(
                    {
                        "sheet": sheet,
                        "cell": cell_address(sheet, r_idx, c_idx + 1),
                        "row": r_idx,
                        "col": c_idx + 1,
                        "value": value,
                        "ref_error": False,
                    }
                )
    return cells


def extract_year(year: int) -> dict:
    path = OFFICIAL_DIR / f"financial_{year}.xlsx"
    if not path.exists():
        raise FileNotFoundError(path)
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    statements: dict[str, list[dict]] = {}
    note_cells: list[dict] = []
    for name in wb.sheetnames:
        rows = list(wb[name].iter_rows(values_only=True))
        st_code = next((k for k, v in STATEMENT_SHEETS.items() if v == name), None)
        if st_code:
            statements[st_code] = extract_statement(name, rows)
        else:
            note_cells.extend(extract_note_cells(name, rows))
    wb.close()
    ref_errors = sum(1 for cs in statements.values() for c in cs if c["ref_error"])
    ref_errors += sum(1 for c in note_cells if c["ref_error"])
    numeric = sum(1 for cs in statements.values() for c in cs if not c["ref_error"])
    numeric += sum(1 for c in note_cells if not c["ref_error"])
    return {
        "schema": "aram.golden/v1",
        "year": year,
        "source_file": f"data/official_statements/financial_{year}.xlsx",
        "source_sha256": sha256,
        "statements": statements,
        "note_cells": note_cells,
        "counts": {"numeric_cells": numeric, "ref_errors": ref_errors},
    }


def write_year(year: int) -> Path:
    payload = extract_year(year)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"official_{year}.json"
    out.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=1) + "\n",
        encoding="utf-8",
    )
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--year", type=int)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    years = [1402, 1403, 1404] if args.all else [args.year]
    if not years or years == [None]:
        ap.error("provide --year N or --all")
    for y in years:
        out = write_year(y)
        data = json.loads(out.read_text(encoding="utf-8"))
        print(
            f"{y}: {out.relative_to(ROOT)} | numeric={data['counts']['numeric_cells']} "
            f"ref_errors={data['counts']['ref_errors']} | sha256={data['source_sha256'][:16]}…"
        )


if __name__ == "__main__":
    main()
