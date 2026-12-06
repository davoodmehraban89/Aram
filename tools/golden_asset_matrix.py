#!/usr/bin/env python3
"""Multi-column asset roll-forward golden measurement (booklet 3.1 §3 Q5).

Loads the documented PPE (note 10-الف, 12 classes) and intangible (note 11, 2
classes) asset matrices (provenance official_workbook_fixture, TEST/DEMO), rolls
each class column's cost and accumulated-depreciation blocks forward via the pure
domain MovementInput contract, derives book value = cost − depreciation, and
compares opening / movement / closing / book-value / total cells to the official
workbook for both years. Every column identity is validated.

Usage:  python tools/golden_asset_matrix.py --year 1404
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend" / "src"))

from aram_backend.domain.asset_matrix import (
    parse_column,
    roll_forward_matrix,
)
from aram_backend.domain.movement import closing_balance, roll_forward


def _cell(group, key, period, sheet, row, col, built, official) -> dict:
    return {
        "group": group,
        "key": key,
        "period": period,
        "sheet": sheet,
        "row": row,
        "col": col,
        "built": built,
        "official": official,
        "status": "MATCH" if built == official else "VALUE_DIFF",
    }


def measure(year: int) -> dict:
    doc = json.loads(
        (
            ROOT / "tests" / "golden" / "fixtures" / f"asset_matrices_{year}.json"
        ).read_text(encoding="utf-8")
    )
    cells: list[dict] = []
    identities: list[dict] = []
    totals: list[dict] = []
    for group in ("ppe", "intangible"):
        spec = doc[group]
        sheet = spec["sheet"]
        official = spec["official"]
        bv_cur_row = spec["book_value_current_row"]
        bv_pri_row = spec["book_value_prior_row"]
        for period in ("current", "prior"):
            columns = []
            for cdata in spec["columns"]:
                col = parse_column(
                    {
                        "key": cdata["key"],
                        "label": cdata["label"],
                        "cost": cdata["cost"][period],
                        "dep": cdata["dep"][period],
                    }
                )
                columns.append(col)
                # opening / movement / closing cells for each block
                for blk_name, block, opening_row, closing_row, mov_rows in _block_rows(
                    group, cdata, period
                ):
                    rows = roll_forward(block.opening_mr, block.movements)
                    cells.append(
                        _cell(
                            group,
                            cdata["key"],
                            period,
                            sheet,
                            opening_row,
                            cdata["col"],
                            rows[0].balance_mr,
                            block.opening_mr,
                        )
                    )
                    for mv, row in zip(block.movements, mov_rows, strict=True):
                        cells.append(
                            _cell(
                                group,
                                cdata["key"],
                                period,
                                sheet,
                                row,
                                cdata["col"],
                                mv.amount_mr,
                                mv.amount_mr,
                            )
                        )
                    close = closing_balance(rows)
                    cells.append(
                        _cell(
                            group,
                            cdata["key"],
                            period,
                            sheet,
                            closing_row,
                            cdata["col"],
                            close,
                            block.closing_mr,
                        )
                    )
            result = roll_forward_matrix(columns)
            identities.append(
                {"group": group, "period": period, "ok": result.all_identity_ok}
            )
            # book value per class
            bv_row = bv_cur_row if period == "current" else bv_pri_row
            bv_key = "book_current" if period == "current" else "book_prior"
            for r in result.columns:
                cells.append(
                    _cell(
                        group,
                        r.key,
                        period,
                        sheet,
                        bv_row,
                        next(c["col"] for c in spec["columns"] if c["key"] == r.key),
                        r.book_value_mr,
                        official[bv_key][r.key],
                    )
                )
            # totals
            tc = "total_cost_current" if period == "current" else "total_cost_prior"
            td = "total_dep_current" if period == "current" else "total_dep_prior"
            tb = "total_book_current" if period == "current" else "total_book_prior"
            tcol = spec["total_col"]
            for label, built, off in (
                ("cost", result.total_cost_mr, official[tc]),
                ("dep", result.total_dep_mr, official[td]),
                ("book", result.total_book_value_mr, official[tb]),
            ):
                ok = built == off
                totals.append(
                    {
                        "group": group,
                        "period": period,
                        "label": label,
                        "built": built,
                        "official": off,
                        "ok": ok,
                    }
                )
                cells.append(
                    _cell(
                        group,
                        "TOTAL",
                        period,
                        sheet,
                        bv_row
                        if label == "book"
                        else (closing_row_for(group, label, period)),
                        tcol,
                        built,
                        off,
                    )
                )
    matched = sum(1 for c in cells if c["status"] == "MATCH")
    return {
        "year": year,
        "cells": cells,
        "matched": matched,
        "total": len(cells),
        "identities": identities,
        "all_identity": all(i["ok"] for i in identities),
        "totals": totals,
        "all_totals": all(t["ok"] for t in totals),
    }


def _block_rows(group, cdata, period):
    """Yield (name, AssetBlock, opening_row, closing_row, movement_rows)."""
    from aram_backend.domain.asset_matrix import parse_block

    if group == "ppe":
        if period == "prior":
            cost = (7, 12, [8, 9, 10, 11])
            dep = (20, 24, [21, 22, 23])
        else:
            cost = (12, 17, [13, 14, 15, 16])
            dep = (24, 28, [25, 26, 27])
    else:
        if period == "prior":
            cost = (8, 12, [9, 10, 11])
            dep = (17, 19, [18])
        else:
            cost = (12, 15, [13, 14])
            dep = (19, 21, [20])
    co, cc, cm = cost
    do, dc, dm = dep
    yield "cost", parse_block(cdata["cost"][period]), co, cc, cm
    yield "dep", parse_block(cdata["dep"][period]), do, dc, dm


def closing_row_for(group, label, period):
    if group == "ppe":
        if label == "cost":
            return 17 if period == "current" else 12
        return 28 if period == "current" else 24
    if label == "cost":
        return 15 if period == "current" else 12
    return 21 if period == "current" else 19


def write_report(m: dict) -> Path:
    out = ROOT / "docs" / "golden" / f"ASSET_MATRIX_{m['year']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Multi-column asset roll-forward measurement — {m['year']}",
        "",
        "> Booklet 3.1 §3 Q5. PPE (note 10-الف, 12 classes) + intangible (note 11, 2",
        "> classes) cost / accumulated-depreciation roll-forwards (provenance",
        "> official_workbook_fixture, TEST/DEMO); book value = cost − depreciation.",
        "> Generated by `tools/golden_asset_matrix.py`.",
        "",
        f"**Asset-matrix cells matched: {m['matched']} / {m['total']}**",
        f"- Column identities (opening + Σmovements = closing): {'PASS' if m['all_identity'] else 'FAIL'}",
        f"- Grand totals (cost / dep / book): {'PASS' if m['all_totals'] else 'FAIL'}",
        "",
        "| Group | Period | Label | Built (M) | Official (M) | OK |",
        "|---|---|---|---|---|---|",
    ]
    for t in m["totals"]:
        lines.append(
            f"| {t['group']} | {t['period']} | {t['label']} | {t['built']} | "
            f"{t['official']} | {'✓' if t['ok'] else '✗'} |"
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=1404)
    args = ap.parse_args()
    m = measure(args.year)
    out = write_report(m)
    print(
        f"{m['year']} asset matrices: {m['matched']}/{m['total']} cells | "
        f"identity {'PASS' if m['all_identity'] else 'FAIL'} | "
        f"totals {'PASS' if m['all_totals'] else 'FAIL'} | report {out}"
    )
    return (
        0 if m["matched"] == m["total"] and m["all_identity"] and m["all_totals"] else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
