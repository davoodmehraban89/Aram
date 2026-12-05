#!/usr/bin/env python3
"""Extract every official MR↔rial cell pair (booklet 3.1 Q0-1; ADR-045).

The official workbooks print most figures in million rial (MR) but a few note
sheets keep a companion raw-rial column. This tool finds those structured
column pairs (a rial column whose values track an MR column within 2 MR across
≥3 rows), records every cell pair, and classifies it against the rounding
policy «گرد سطری + تخصیص باقی‌مانده» (row half-up rounding + residual allocation):

* ``HALF_UP``  — official MR == round_half_up(rial / 1e6);
* ``RESIDUAL`` — official MR == round_half_up(rial / 1e6) ± 1, the integer
  residual allocated to a display line so the printed rows sum to the printed
  total (the largest-remainder method, ``domain.money.allocate_remainder``);
* ``ANOMALY``  — |delta| ≥ 2, a stale/contaminated source column, documented.

Output: ``tests/golden/official_rounding_pairs.json`` (data fixture, provenance
``official_workbook_rounding_pairs``). Read-only; no source value is changed.

Usage::

    python tools/official_rounding_pairs.py
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
M = Decimal(1_000_000)
MAIN_SHEETS = {"سودوزيان", "وضعيت مالي", "حقوق مالكانه", "جريان هاي نقدي"}
YEARS = ("1404", "1403", "1402")


def half_up(rial: Decimal) -> int:
    return int((Decimal(rial) / M).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def extract_year(year: str) -> tuple[list[dict], str]:
    path = ROOT / "data" / "official_statements" / f"financial_{year}.xlsx"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    pairs: list[dict] = []
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        ncols = max((len(r) for r in rows), default=0)
        rial_cols = [
            c
            for c in range(ncols)
            if any(
                isinstance(r[c], (int, float)) and abs(r[c]) >= 1e9
                for r in rows
                if c < len(r)
            )
        ]
        mr_cols = [
            c
            for c in range(ncols)
            if any(
                isinstance(r[c], (int, float)) and 1 <= abs(r[c]) < 1e8
                for r in rows
                if c < len(r)
            )
        ]
        for rc in rial_cols:
            best: tuple[int, list[int]] | None = None
            for mc in mr_cols:
                hits = [
                    ri
                    for ri, r in enumerate(rows)
                    if rc < len(r)
                    and mc < len(r)
                    and isinstance(r[rc], (int, float))
                    and isinstance(r[mc], (int, float))
                    and abs(r[rc]) >= 1e9
                    and abs(r[mc]) >= 1
                    and abs(r[rc] / 1e6 - r[mc]) <= 2
                ]
                if len(hits) >= 3 and (
                    best is None
                    or len(hits) > len(best[1])
                    or (len(hits) == len(best[1]) and abs(mc - rc) < abs(best[0] - rc))
                ):
                    best = (mc, hits)
            if best is None:
                continue
            mc, hits = best
            for ri in hits:
                rial = rows[ri][rc]
                mr = rows[ri][mc]
                hu = half_up(Decimal(str(rial)))
                delta = mr - hu
                cls = (
                    "HALF_UP"
                    if delta == 0
                    else "RESIDUAL"
                    if abs(delta) == 1
                    else "ANOMALY"
                )
                pairs.append(
                    {
                        "year": year,
                        "sheet": sn,
                        "sheet_kind": "main" if sn in MAIN_SHEETS else "note",
                        "row": ri,
                        "rial_col": rc,
                        "mr_col": mc,
                        "rial": rial,
                        "mr": mr,
                        "half_up": hu,
                        "delta": delta,
                        "policy_class": cls,
                    }
                )
    wb.close()
    return pairs, sha


def main() -> None:
    all_pairs: list[dict] = []
    sha: dict[str, str] = {}
    for year in YEARS:
        ps, s = extract_year(year)
        all_pairs.extend(ps)
        sha[year] = s
    # Deduplicate by cell identity.
    seen: set[tuple] = set()
    ded: list[dict] = []
    for p in all_pairs:
        k = (p["year"], p["sheet"], p["row"], p["rial_col"], p["mr_col"])
        if k in seen:
            continue
        seen.add(k)
        ded.append(p)
    summary = {
        y: dict(Counter(p["policy_class"] for p in ded if p["year"] == y))
        for y in YEARS
    }
    anomalies = [
        {
            "year": p["year"],
            "sheet": p["sheet"],
            "row": p["row"],
            "rial_col": p["rial_col"],
            "mr_col": p["mr_col"],
            "delta": p["delta"],
            "reason": "stale/contaminated raw-rial source column (|delta|>=2)",
        }
        for p in ded
        if p["policy_class"] == "ANOMALY"
    ]
    out = {
        "provenance": "official_workbook_rounding_pairs",
        "generated_by": "tools/official_rounding_pairs.py",
        "policy": "row_round_half_up_plus_residual_allocation",
        "source_sha256": sha,
        "summary": summary,
        "anomalies": anomalies,
        "pairs": ded,
    }
    dest = ROOT / "tests" / "golden" / "official_rounding_pairs.json"
    dest.write_text(
        json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"wrote {dest.relative_to(ROOT)}: {len(ded)} pairs")
    for y in YEARS:
        print(f"  {y}: {summary[y]}")
    print(f"  anomalies (|delta|>=2): {len(anomalies)}")


if __name__ == "__main__":
    main()
