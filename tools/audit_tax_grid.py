"""Read-only, cell-level witness for official sheet 28, note 20-2.

Run from the repository root: python tools/audit_tax_grid.py
Outputs Markdown to stdout; never writes to either source workbook.
This is a forensic report, not a note layout or a source of derived cells.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    official = ROOT / "data/official_statements/financial_1404.xlsx"
    ledger = ROOT / "data/source_ledgers/source_1404.xlsx"
    truth = json.loads((ROOT / "tests/golden/official_1404.json").read_text())
    cells = [
        c for c in truth["note_cells"] if c["sheet"] == "28" and 17 <= c["row"] <= 44
    ]
    wb = openpyxl.load_workbook(official, data_only=True)
    sheet = wb["28"]
    groups: dict[tuple, list[int]] = defaultdict(lambda: [0] * 7)
    source = openpyxl.load_workbook(ledger, read_only=True, data_only=True)
    headers = list(
        next(source.active.iter_rows(min_row=2, max_row=2, values_only=True))
    )
    # Source includes a pre-header row; year is column 7, not column 6.
    for row in source.active.iter_rows(min_row=3, values_only=True):
        if row[6] not in (1403, 1404) or str(row[9]) != "388519":
            continue
        key = (row[6], str(row[0]), str(row[9]), str(row[2]))
        group = groups[key]
        group[0] += 1
        for i, col in enumerate((19, 20, 21, 22, 23, 25), 1):
            value = row[col]
            if isinstance(value, (int, float)):
                if int(value) != value:
                    raise ValueError("Non-integral source amount")
                group[i] += int(value)
    source.close()
    print("# Tax grid 20-2 — read-only cell witness\n")
    print(
        "Reproduce: `python tools/audit_tax_grid.py > docs/analysis/TAX_GRID_20_2.md`\n"
    )
    for path in (official, ledger):
        print(
            f"- `{path.relative_to(ROOT)}` SHA-256: `{hashlib.sha256(path.read_bytes()).hexdigest()}`"
        )
    print(
        f"\nScope: **{len(cells)}** golden numeric cells on sheet 28, rows 17–44. "
        "This is not the entire sheet. Year headers, hidden rows and auxiliary "
        "columns remain explicit; none is silently dropped.\n"
    )
    print("## Source account query\n")
    print(
        "Predicate: `year in (1403,1404) AND AccountId = 388519`, across **all** notes. "
        "Amounts below are raw rials; blank numeric fields contribute zero, "
        "which does not imply that a movement was recorded.\n"
    )
    print("Source headers: `" + " | ".join(str(h) for h in headers[:26]) + "`\n")
    print(
        "| year | note | AccountId | detail | rows | OPENING | Debit | Credit | PERIODTURNOVER | CLOSING | statement balance |"
    )
    print("|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for key, values in sorted(groups.items()):
        print("| " + " | ".join(map(str, (*key, *values))) + " |")
    print("\n## Cell-level inventory\n")
    print(
        "Values are cached official values, **not** engine results. "
        "Column B identifies the tax assessment year, not the source ledger period. "
        "A blank B is left blank. `historical raw` flags rows 20–32, whose amounts "
        "are not safely convertible by a global rounding rule.\n"
    )
    print(
        "| cell | assessment year (B) | hidden row | field | raw value | evidence class |"
    )
    print("|---|---|---|---|---:|---|")
    fields = {
        2: "year",
        5: "declared profit/loss",
        7: "declared taxable income",
        9: "declared tax",
        11: "assessed tax",
        13: "final tax",
        15: "paid",
        17: "current payable",
        19: "comparative payable",
    }
    for cell in cells:
        r, c = cell["row"], cell["col"]
        value = sheet.cell(r, c).value
        if value != cell["value"]:
            raise ValueError(f"Golden/workbook disagreement: {cell['cell']}")
        if r == 17 or c == 2:
            reason = "year label, not an amount"
        elif r == 44 and c in (17, 19):
            year = 1404 if c == 17 else 1403
            group = groups.get((year, "21", "388519", "ماليات پرداختني"))
            if group is None:
                raise ValueError(f"Missing note 21 source balance for {year}")
            balance = -group[-1]
            expected = int(
                (Decimal(balance) / 1_000_000).quantize(
                    Decimal(1), rounding=ROUND_HALF_UP
                )
            )
            if expected != value:
                raise ValueError(f"Closing balance disagrees at {cell['cell']}")
            reason = f"ledger note 21, {year}; sign reversed / 1e6, half-up"
        elif c not in fields:
            reason = "auxiliary column; no asserted ledger mapping"
        elif 20 <= r <= 32:
            reason = "historical raw; no asserted assessment-year mapping"
        else:
            reason = "assessment schedule; no asserted assessment-year mapping"
        label = sheet.cell(r, 2).value
        print(
            f"| {sheet.cell(r, c).coordinate} | {label if label is not None else ''} "
            f"| {bool(sheet.row_dimensions[r].hidden)} | {fields.get(c, 'auxiliary')} "
            f"| {value} | {reason} |"
        )
    print("\n## Findings and limits\n")
    print(
        "- Q44=8,833,412 and S44=4,285,509 reconcile independently to note 21 "
        "statement balances. This proves two closing totals, not their assessment-year allocation."
    )
    print(
        "- Account 388519 also has note 13 rows with nonzero debit/credit. "
        "The assertion that this account has no movements is false; only its "
        "note 21 summary rows lack them. Note 13 is classified as VAT prepayments, "
        "so its turnover must not be relabelled as income-tax payments without a documented bridge."
    )
    print(
        "- Hidden historical rows repeat years (1388–1393); O24 and O31 differ "
        "(1,227,150,992,000 vs 1,452,399,000,000). They are not interchangeable "
        "copies and must not be summed as one schedule."
    )
    print(
        "- All inspected grid values are constants in the workbook. Zero cells "
        "are not evidence of a derivation; neither are copied comparative cells."
    )
    print(
        "- No layout is published and no matrix gain is claimed. Remaining "
        "cells require a documented tax-assessment-year mapping or an authorised "
        "assessment schedule. This query does not prove that every possible "
        "ledger reconstruction is impossible."
    )
    wb.close()


if __name__ == "__main__":
    main()
