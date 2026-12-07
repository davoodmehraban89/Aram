"""Read-only analytical probes, not approved note layouts or derived engine cells."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]


def candidates(groups: dict[str, int] | None) -> tuple[int | None, ...]:
    """Keep missing source distinct from a real zero; round once per candidate."""
    if not groups:
        return (None, None, None)

    def mr(value: int) -> int:
        return int(
            (Decimal(value) / 1_000_000).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        )

    return (
        mr(-sum(groups.values())),
        mr(-min(groups.values())),
        mr(-sum(value for value in groups.values() if value < 0)),
    )


def main() -> None:
    official = ROOT / "data/official_statements/financial_1404.xlsx"
    source = ROOT / "data/source_ledgers/source_1404.xlsx"
    wb = openpyxl.load_workbook(official, read_only=True, data_only=True)
    parties = {}
    for name in ("25", "26"):
        parties[name] = [
            (n, str(row[0]), row[6], row[8])
            for n, row in enumerate(wb[name].iter_rows(values_only=True), 1)
            if isinstance(row[0], (int, float)) and row[0] > 10**10
        ]
    wb.close()
    codes = {code for rows in parties.values() for _, code, *_ in rows}
    sums: dict[tuple[int, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    wb = openpyxl.load_workbook(source, read_only=True, data_only=True)
    for row in wb.active.iter_rows(min_row=3, values_only=True):
        if (
            str(row[0]) != "12-1"
            or row[6] not in (1403, 1404)
            or str(row[13]) not in codes
        ):
            continue
        if row[25] is not None:
            if int(row[25]) != row[25]:
                raise ValueError("Non-integral source statement balance")
            sums[(row[6], str(row[13]))][str(row[9])] += int(row[25])
    wb.close()
    print("# Counterparty notes 18-1-2 / 18-1-3 — independent reprobe\n")
    print(
        "Reproduce: `python tools/audit_counterparty_notes.py > docs/analysis/COUNTERPARTY_REPROBE_1404.md`\n"
    )
    for path in (source, official):
        print(
            f"- `{path.relative_to(ROOT)}` SHA-256 `{hashlib.sha256(path.read_bytes()).hexdigest()}`"
        )
    print(
        "\nScope: sheet 25 (23 parties, 46 cells) and 26 (20 parties, 40 cells), "
        "G=current 1404 / I=comparative 1403, million rials. Query ledger note 12-1, "
        "year, T2_CODE (column N), aggregate statement balance (Z) by AccountId (J). "
        "Year is G in the source; do not confuse source coordinates with target coordinates.\n"
    )
    print(
        "Candidates, all **analytical only**: A = negate sum of all accounts; "
        "B = negate minimum account total; C = negate sum of negative account totals. "
        "Round each final candidate half-up to MR, without global residual allocation. "
        "Missing source stays MISSING, never zero. None is an approved accounting selection rule.\n"
    )
    for name, rows in parties.items():
        results = []
        matches = [0, 0, 0]
        for n, code, current, prior in rows:
            for year, value, col in ((1404, current, "G"), (1403, prior, "I")):
                groups = sums.get((year, code))
                predicted = candidates(groups)
                for i, amount in enumerate(predicted):
                    matches[i] += amount is not None and amount == value
                results.append((f"{col}{n}", year, code, value, predicted, groups))
        print(f"## Sheet {name}\n")
        print(
            f"Exact matches A/B/C: **{matches[0]}/{len(results)}**, **{matches[1]}/{len(results)}**, **{matches[2]}/{len(results)}**.\n"
        )
        print(
            "| cell | year | T2_CODE | unit | official | A | B | C | C status | provenance / raw account totals (rial) |"
        )
        print("|---|---|---|---|---:|---:|---:|---:|---|---|")
        for coord, year, code, value, predicted, groups in results:
            display = ["MISSING" if x is None else str(x) for x in predicted]
            status = (
                "MISSING"
                if predicted[2] is None
                else ("MATCH" if predicted[2] == value else "VALUE_DIFF")
            )
            evidence = "; ".join(
                f"{key}: {amount}" for key, amount in sorted((groups or {}).items())
            )
            print(
                f"| {coord} | {year} | {code} | MR | {value} | {' | '.join(display)} | {status} | analytical ledger probe only; {evidence or 'no source'} |"
            )
    print(
        "\n## Disposition\n\n"
        "- Source absence is **not** established for these party tables; the dimension exists. "
        "Selection by sign is a hypothesis, not accounting evidence. Do not pick a rule solely to maximise parity.\n"
        "- No engine/layout/fixture/denominator changed. Before/after production matrix is unchanged: "
        "1009/3485 (الف), 1032/5357 (ب), tested current statement cells 28/28. "
        "Both tables remain without a published engine layout; the numbers above are NOT new derived-cell counts.\n"
        "- Sheet 26 C has two nonmissing value differences (I17 and G24) and one missing "
        "comparative source (I22). This does not reproduce the old claimed three residual coordinates; "
        "that historical result must not be treated as verified. Rounding/account selection definitions matter.\n"
        "- To publish a pack rule, document the account selection/netting basis, period-specific "
        "membership, missing-source policy, rounding and subtotal policy with independent evidence. "
        "No zero is fabricated for the absent 1403 T2_CODE 22300000158698."
    )


if __name__ == "__main__":
    main()
