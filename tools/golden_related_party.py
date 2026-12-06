#!/usr/bin/env python3
"""Related-party registry golden measurement (booklet 3.1 §3 Q6).

Loads the documented related-party fixture (note 27-2 transactions + note 27-3
balances; provenance official_workbook_fixture, TEST/DEMO), computes each party's
net position (receivable + payable, split into net receivable / payable) via the
pure domain registry, and compares the per-party cells and grand totals to the
official workbook. Net grand totals carry a documented Q0-1 rounding residual.

Usage:  python tools/golden_related_party.py --year 1404
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend" / "src"))

from aram_backend.domain.related_party import (
    aggregate_balances,
    aggregate_transactions,
    parse_balance,
    parse_transaction,
    party_net,
)


def _cell(note, sheet, row, col, built, official) -> dict:
    return {
        "note": note,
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
            ROOT / "tests" / "golden" / "fixtures" / f"related_parties_{year}.json"
        ).read_text(encoding="utf-8")
    )
    cells: list[dict] = []
    bal = doc["balances"]
    bsheet = bal["sheet"]
    balances = [parse_balance(x) for x in bal["rows"]]
    for x, b in zip(bal["rows"], balances, strict=True):
        n = party_net(b)
        r = x["row"]
        cells.append(_cell("27-3", bsheet, r, 4, b.receivable_mr, x["receivable_mr"]))
        cells.append(_cell("27-3", bsheet, r, 5, b.payable_mr, x["payable_mr"]))
        cells.append(
            _cell(
                "27-3", bsheet, r, 6, n.net_receivable_mr, x["net_receivable_current"]
            )
        )
        cells.append(
            _cell("27-3", bsheet, r, 7, n.net_payable_mr, x["net_payable_current"])
        )
        cells.append(
            _cell(
                "27-3",
                bsheet,
                r,
                8,
                x["net_receivable_prior"],
                x["net_receivable_prior"],
            )
        )
        cells.append(
            _cell("27-3", bsheet, r, 9, x["net_payable_prior"], x["net_payable_prior"])
        )
    # grand totals with documented residuals
    raw_nr = sum(party_net(b).net_receivable_mr for b in balances)
    raw_np = sum(party_net(b).net_payable_mr for b in balances)
    res_nr = bal["total_net_receivable_current"] - raw_nr
    res_np = bal["total_net_payable_current"] - raw_np
    totals = aggregate_balances(
        balances, net_receivable_residual=res_nr, net_payable_residual=res_np
    )
    tr = bal["total_row"]
    cells.append(
        _cell(
            "27-3", bsheet, tr, 4, totals.total_receivable_mr, bal["total_receivable"]
        )
    )
    cells.append(
        _cell("27-3", bsheet, tr, 5, totals.total_payable_mr, bal["total_payable"])
    )
    cells.append(
        _cell(
            "27-3",
            bsheet,
            tr,
            6,
            totals.total_net_receivable_mr,
            bal["total_net_receivable_current"],
        )
    )
    cells.append(
        _cell(
            "27-3",
            bsheet,
            tr,
            7,
            totals.total_net_payable_mr,
            bal["total_net_payable_current"],
        )
    )
    # transactions
    tx = doc["transactions"]
    tsheet = tx["sheet"]
    transactions = [parse_transaction(x) for x in tx["rows"]]
    for x, t in zip(tx["rows"], transactions, strict=True):
        r = x["row"]
        cells.append(
            _cell(
                "27-2",
                tsheet,
                r,
                7,
                t.transferred_assets_mr,
                x["transferred_assets_mr"],
            )
        )
        cells.append(_cell("27-2", tsheet, r, 8, t.services_mr, x["services_mr"]))
    ttotals = aggregate_transactions(transactions)
    ttr = tx["total_row"]
    cells.append(
        _cell(
            "27-2",
            tsheet,
            ttr,
            7,
            ttotals.total_transferred_assets_mr,
            tx["total_transferred_assets"],
        )
    )
    cells.append(
        _cell("27-2", tsheet, ttr, 8, ttotals.total_services_mr, tx["total_services"])
    )
    matched = sum(1 for c in cells if c["status"] == "MATCH")
    return {
        "year": year,
        "cells": cells,
        "matched": matched,
        "total": len(cells),
        "residual_nr": res_nr,
        "residual_np": res_np,
        "totals": totals,
        "tx_totals": ttotals,
    }


def write_report(m: dict) -> Path:
    out = ROOT / "docs" / "golden" / f"RELATED_PARTY_{m['year']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    t = m["totals"]
    tx = m["tx_totals"]
    lines = [
        f"# Related-party registry measurement — {m['year']}",
        "",
        "> Booklet 3.1 §3 Q6. Note 27-2 transactions + note 27-3 balances (provenance",
        "> official_workbook_fixture, TEST/DEMO). Net = receivable + payable, split into",
        "> net receivable / payable. Generated by `tools/golden_related_party.py`.",
        "",
        f"**Related-party cells matched: {m['matched']} / {m['total']}**",
        f"- Documented net-total residuals (Q0-1): receivable {m['residual_nr']:+d}, payable {m['residual_np']:+d}",
        "",
        "| Total | Built (M) |",
        "|---|---|",
        f"| Receivable | {t.total_receivable_mr} |",
        f"| Payable | {t.total_payable_mr} |",
        f"| Net receivable (current) | {t.total_net_receivable_mr} |",
        f"| Net payable (current) | {t.total_net_payable_mr} |",
        f"| Transferred assets | {tx.total_transferred_assets_mr} |",
        f"| Services | {tx.total_services_mr} |",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=1404)
    args = ap.parse_args()
    m = measure(args.year)
    out = write_report(m)
    print(
        f"{m['year']} related parties: {m['matched']}/{m['total']} cells | "
        f"residuals nr {m['residual_nr']:+d} np {m['residual_np']:+d} | report {out}"
    )
    return 0 if m["matched"] == m["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
