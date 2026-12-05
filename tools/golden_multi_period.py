#!/usr/bin/env python3
"""Three-column golden measurement (booklet 3 B1-04 wiring; ADR-040/042).

Demonstrates the multi-period mechanism on real data: builds the current period
(1404) and the prior period as-reported (1403) from their own ledgers, assembles
the three columns via ``domain/restatement.three_column`` with a documented
RestatementSet, and compares each column to the official 1404 workbook:

    col 6  -> current            (1404)
    col 8  -> prior_restatement  (1403 restated)
    col 10 -> prior_opening      (1403 opening basis)

Honest boundary (ADR-042): the official comparative columns are a *re-presentation*
of the prior period, not its raw ledger build. The current column reproduces from
the 1404 ledger; the comparative columns require the owner's documented
re-presentation + restatement deltas (absent from every ledger). With an empty
RestatementSet, prior_restatement == prior_opening == the raw prior build, and the
comparative gaps are classified VALUE_DIFF with that proven cause — never a bug,
never fabricated. #REF! cells are excluded.

Usage::

    python tools/golden_multi_period.py --year 1404 --prior 1403
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend" / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import golden_matrix as gm
from aram_backend.domain.prior_statement import parse_prior_statement_import
from aram_backend.domain.restatement import (
    RestatementSet,
    parse_restatement_set,
    three_column,
)

# Official 1404 workbook column -> three-column contract (BS sheet).
COLUMN_MAP = {"current": 6, "prior_restatement": 8, "prior_opening": 10}


def official_columns(year: int, statement: str) -> dict[str, dict[str, int]]:
    """Extract {column_name: {note: value}} from the official golden JSON."""
    golden = json.loads(
        (ROOT / "tests" / "golden" / f"official_{year}.json").read_text(
            encoding="utf-8"
        )
    )
    out: dict[str, dict[str, int]] = {name: {} for name in COLUMN_MAP}
    for cell in golden["statements"].get(statement, []):
        note = cell["internal_note"] or cell["printed_note"]
        if not note or cell["ref_error"]:
            continue
        for name, col in COLUMN_MAP.items():
            if cell["col"] == col:
                out[name][note] = cell["value"]
    return out


def measure(year: int, prior: int, statement: str = "BS") -> dict:
    section_map = json.loads(
        (ROOT / "tools" / "golden_section_map.json").read_text(encoding="utf-8")
    )
    rules = json.loads(
        (ROOT / "tools" / "golden_is_rules.json").read_text(encoding="utf-8")
    )
    with tempfile.TemporaryDirectory() as td:
        cur_totals = gm.engine_note_totals(
            year, section_map[str(year)], Path(td), rules.get(str(year), {})
        )
        pri_totals = gm.engine_note_totals(
            prior, section_map[str(prior)], Path(td), rules.get(str(prior), {})
        )
    # Q3: documented comparative fixtures (official-workbook provenance, TEST/DEMO).
    # RestatementSet bridges the prior ledger build to the restated column; the
    # PriorStatementImport supplies the opening basis. Absent -> legacy empty set.
    fix_dir = ROOT / "tests" / "golden" / "fixtures"
    rpath = fix_dir / f"restatement_{prior}.json"
    opath = fix_dir / f"prior_statement_{prior - 1}.json"
    restatement = (
        parse_restatement_set(json.loads(rpath.read_text(encoding="utf-8")))
        if rpath.exists()
        else RestatementSet(year=prior)
    )
    opening = None
    if opath.exists():
        opening = parse_prior_statement_import(
            json.loads(opath.read_text(encoding="utf-8"))
        ).column(statement)
    columns = three_column(
        cur_totals.get(statement, {}),
        pri_totals.get(statement, {}),
        restatement,
        statement,
        opening=opening,
    )
    official = official_columns(year, statement)
    rows = []
    for note in sorted(columns):
        row = {"note": note}
        for name in COLUMN_MAP:
            built = columns[note][name]
            off = official[name].get(note)
            row[name] = {
                "built": built,
                "official": off,
                "status": gm.classify(built, off),
            }
        rows.append(row)
    counts = {name: defaultdict(int) for name in COLUMN_MAP}
    for row in rows:
        for name in COLUMN_MAP:
            counts[name][row[name]["status"]] += 1
    return {
        "year": year,
        "prior": prior,
        "statement": statement,
        "rows": rows,
        "counts": counts,
    }


def write_report(m: dict) -> Path:
    out = ROOT / "docs" / "golden" / f"MULTIPERIOD_{m['year']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Multi-period three-column measurement — {m['year']} (prior {m['prior']})",
        "",
        "> Booklet 3.1 §3 Q3 (ADR-040/042). Current + prior built from their own",
        "> ledgers; `prior_restatement` = prior build + documented RestatementSet,",
        "> `prior_opening` = documented PriorStatementImport (official note 22).",
        "> Fixtures carry provenance official_workbook_fixture (TEST/DEMO only).",
        f"> Generated by `tools/golden_multi_period.py --year {m['year']} --prior {m['prior']}`.",
        "",
        "## Per-column status counts",
        "",
        "| Column | MATCH | ROUND | VALUE_DIFF | MISSING_ENGINE | MISSING_OFFICIAL |",
        "|---|---|---|---|---|---|",
    ]
    for name in COLUMN_MAP:
        c = m["counts"][name]
        lines.append(
            f"| {name} | {c.get('MATCH', 0)} | {c.get('ROUND', 0)} | "
            f"{c.get('VALUE_DIFF', 0)} | {c.get('MISSING_ENGINE', 0)} | "
            f"{c.get('MISSING_OFFICIAL', 0)} |"
        )
    lines += [
        "",
        "## Per-note cells",
        "",
        (
            "| Note | current built/official | prior_restatement built/official | "
            "prior_opening built/official |"
        ),
        "|---|---|---|---|",
    ]
    for row in m["rows"]:
        cells = []
        for name in COLUMN_MAP:
            d = row[name]
            cells.append(f"{d['built']} / {d['official']} ({d['status']})")
        lines.append(f"| {row['note']} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Interpretation (Q3 comparative columns)",
        "",
        "The **current** column reproduces from the reporting-period ledger. The",
        "**prior_restatement** column = the prior period's own ledger build + the",
        "documented RestatementSet delta (official note 22 corrections reconciled to",
        "the build; any ±1 million-rial rounding boundary is absorbed into the delta,",
        "Q0-1). The **prior_opening** column = the documented PriorStatementImport —",
        "the prior-prior year-end as re-presented per official note 22. Both fixtures",
        "are owner re-presentation data absent from every ledger (§8 rules 11/13),",
        "transcribed with provenance `official_workbook_fixture` (TEST/DEMO only);",
        "real-mode year approval rejects that provenance (Q2). The engine applies the",
        "documented inputs arithmetically and never fabricates a comparative value.",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--prior", type=int, required=True)
    ap.add_argument("--statement", default="BS")
    args = ap.parse_args()
    m = measure(args.year, args.prior, args.statement)
    out = write_report(m)
    summary = " | ".join(
        f"{name} {m['counts'][name].get('MATCH', 0)}/{len(m['rows'])}"
        for name in COLUMN_MAP
    )
    print(f"{args.year} {args.statement}: {summary} | report {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
