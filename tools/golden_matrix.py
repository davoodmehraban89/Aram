#!/usr/bin/env python3
"""Golden matrix (booklet 3 §6, D1-02 / T1-01).

Runs the real engine pipeline for a year, compares its output **cell-by-cell** to
the golden official JSON (``tests/golden/official_<year>.json``), and writes
``docs/golden/MATRIX_<year>.md``. The headline metric is the only progress measure:

    matched numeric cells ÷ total numeric cells (excluding #REF!)

Per-cell status: MATCH, SIGN_ONLY, ROUND, MISSING_ENGINE, MISSING_OFFICIAL,
VALUE_DIFF. After B1-02 no SIGN_ONLY/ROUND should remain; a VALUE_DIFF without a
proven cause is a bug. #REF! cells are REF_ERROR (excluded from the denominator).

The note→section classification is read from ``tools/golden_section_map.json``
(data, not source code). The engine builds BS/IS note totals today; note-table
cells are MISSING_ENGINE until the K1–K9 note engines land (P2+).

Usage::

    python tools/golden_matrix.py --year 1404
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend" / "src"))

from aram_backend.database import build_engine, ensure_triggers
from aram_backend.domain.adjustment import parse_adjustments
from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot
from aram_backend.domain.normalization import normalize_fa
from aram_backend.ingestion import register_source_document
from aram_backend.ledger_parser import parse_ledger
from aram_backend.models import (
    Company,
    FinancialStatement,
    FiscalYear,
    MappingRule,
    NoteDefinition,
    StatementLine,
    StatementType,
)
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.schema import require_triggers, upgrade_to_head
from aram_backend.services.source_store import SourceStore
from aram_backend.services.statement_build import build_statements
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

M = Decimal(1_000_000)
ROUND_TOLERANCE = 2  # million rial; classification only, never a pass tolerance


def to_million(rial: Decimal) -> int:
    return int((Decimal(rial) / M).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def source_note_codes(
    path: Path, year: int, split: dict | None = None
) -> dict[str, set[str]]:
    """Map printed note -> account codes, applying the company kol-split (K-5).

    ``split`` routes a ledger note that the official splits into several printed
    notes (e.g. ledger note 6 -> printed 6 for kol 71 / 7 for kol 81). The ledger
    note is a hint; the pack rule wins (booklet §8 rule 1).
    """
    split = split or {}
    wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    ws = wb["Source"]
    rows = ws.iter_rows(values_only=True)
    next(rows)
    header = next(rows)
    idx = {normalize_fa(str(h)): i for i, h in enumerate(header) if h is not None}

    def col(name: str):
        return idx.get(normalize_fa(name))

    ni, yi, ki, hi = col("یادداشت کل"), col("year"), col("kol"), col("حساب")
    t1, t2, t3, t4 = col("T1_CODE"), col("T2_CODE"), col("T3_CODE"), col("T4_CODE")
    out: dict[str, set[str]] = defaultdict(set)

    def cell(v, i):
        return v[i] if i is not None and i < len(v) else None

    for vals in rows:
        if not any(v is not None for v in vals):
            continue
        if str(cell(vals, yi)) != str(year):
            continue
        note = cell(vals, ni)
        note = str(note).strip() if note is not None else ""
        if not note or note in {"-", "--", "#N/A", "None", "0"}:
            continue
        lv = ledger_to_pilot(
            kol=str(cell(vals, ki)) if cell(vals, ki) is not None else None,
            hesab=str(cell(vals, hi)) if cell(vals, hi) is not None else "",
            t1=str(cell(vals, t1)) if cell(vals, t1) is not None else None,
            t2=str(cell(vals, t2)) if cell(vals, t2) is not None else None,
            t3=str(cell(vals, t3)) if cell(vals, t3) is not None else None,
            t4=str(cell(vals, t4)) if cell(vals, t4) is not None else None,
            row=0,
        )
        # Route a split ledger note to its printed note by kol (pack rule wins).
        printed = note
        if note in split:
            kol_str = str(cell(vals, ki)) if cell(vals, ki) is not None else ""
            printed = split[note].get(kol_str, note)
        out[printed].add(canonical_full_code(lv))
    wb.close()
    return out


def engine_note_totals(
    year: int, section_map: dict, workdir: Path, rules: dict | None = None
) -> dict[str, dict[str, int]]:
    """Build BS/IS/CF/EQ for the year and return {statement: {note: million_rial}}.

    ``rules`` carries the company IS presentation data (kol-split, rounding unit,
    extra printed notes) from ``tools/golden_is_rules.json`` (B1-02, K-2/K-5).
    """
    rules = rules or {}
    section_map = {**section_map, **rules.get("notes", {})}
    rounding = rules.get("rounding_unit", {})
    display_groups = rules.get("display_group", {})
    src = ROOT / "data" / "source_ledgers" / f"source_{year}.xlsx"
    if not src.exists():
        src = ROOT / "data" / "source_ledgers" / "source_1403.xlsx"  # 1402 lives here
    db = workdir / f"matrix_{year}.db"
    url = f"sqlite:///{db}"
    upgrade_to_head(url)
    eng = build_engine(url)
    ensure_triggers(eng)
    require_triggers(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    store = SourceStore(str(workdir / f"store_{year}"))
    totals: dict[str, dict[str, int]] = {}
    with factory() as s:
        co = Company(code=f"G{year}", name="golden")
        s.add(co)
        s.flush()
        fy = FiscalYear(company_id=co.id, year=year)
        s.add(fy)
        s.flush()
        yid = fy.id
        content = src.read_bytes()
        sd = register_source_document(
            s,
            year_id=yid,
            filename=src.name,
            document_type="general_ledger",
            content=content,
            store=store,
        )
        skipped: list = []
        records = [
            r
            for r in parse_ledger(content, src.name, tolerant=True, skipped=skipped)
            if r.source_year == year
        ]
        import_ledger_balances(
            s, year_id=yid, source_document_id=sd.id, records=records, import_version=1
        )
        nm = source_note_codes(src, year, split=rules.get("split_by_kol", {}))
        created: set[str] = set()
        for note, codes in sorted(nm.items()):
            cls = section_map.get(note)
            if cls is None:
                continue
            st, sec = cls
            cfg = {
                "statement": st,
                "section": sec,
                "rounding_unit": rounding.get(note, "total"),
            }
            if note in display_groups:
                cfg["display_group"] = display_groups[note]
            nd = NoteDefinition(
                year_id=yid,
                note_number=note,
                title=f"note {note}",
                configuration_json=cfg,
            )
            s.add(nd)
            s.flush()
            created.add(note)
            for code in sorted(codes):
                s.add(
                    MappingRule(
                        year_id=yid,
                        rule_key=f"{code}->{nd.id}",
                        account_code=code,
                        target_note_id=nd.id,
                        mapping_type="closing",
                    )
                )
        # Derived notes (e.g. the tax charge 20-3) have no ledger rows; create
        # them with no mapping so a documented adjustment can set their value.
        for note, cls in rules.get("notes", {}).items():
            if note in created:
                continue
            st, sec = cls
            cfg = {
                "statement": st,
                "section": sec,
                "rounding_unit": rounding.get(note, "total"),
            }
            if note in display_groups:
                cfg["display_group"] = display_groups[note]
            s.add(
                NoteDefinition(
                    year_id=yid,
                    note_number=note,
                    title=f"note {note}",
                    configuration_json=cfg,
                )
            )
            created.add(note)
        s.flush()
        adjustments = parse_adjustments(rules.get("adjustments", []))
        build_statements(
            s,
            yid,
            statement_types=("BS", "IS", "CF", "EQ"),
            adjustments=adjustments,
            actor="golden-measurement",
        )
        notes = {n.id: n for n in s.scalars(select(NoteDefinition))}
        for code in ("BS", "IS", "CF", "EQ"):
            st = s.scalar(
                select(FinancialStatement)
                .where(FinancialStatement.statement_type == StatementType(code))
                .order_by(FinancialStatement.version.desc())
                .limit(1)
            )
            per_note: dict[str, int] = {}
            if st is not None:
                for ln in s.scalars(
                    select(StatementLine).where(StatementLine.statement_id == st.id)
                ):
                    n = notes.get(ln.target_note_id)
                    if n is None:
                        continue
                    per_note[n.note_number] = per_note.get(
                        n.note_number, 0
                    ) + to_million(ln.mapped_total or Decimal(0))
            totals[code] = per_note
        s.commit()
    return totals


def classify(built, official) -> str:
    if built is None and official is None:
        return "MISSING_OFFICIAL"
    if built is None:
        return "MISSING_ENGINE"
    if official is None:
        return "MISSING_OFFICIAL"
    if built == official:
        return "MATCH"
    if built == -official:
        return "SIGN_ONLY"
    if abs(built - official) <= ROUND_TOLERANCE:
        return "ROUND"
    return "VALUE_DIFF"


def build_matrix(year: int) -> dict:
    golden = json.loads(
        (ROOT / "tests" / "golden" / f"official_{year}.json").read_text(
            encoding="utf-8"
        )
    )
    section_map = json.loads(
        (ROOT / "tools" / "golden_section_map.json").read_text(encoding="utf-8")
    )[str(year)]
    rules = json.loads(
        (ROOT / "tools" / "golden_is_rules.json").read_text(encoding="utf-8")
    ).get(str(year), {})
    with tempfile.TemporaryDirectory() as td:
        totals = engine_note_totals(year, section_map, Path(td), rules)
    # Statement cells: current-period main amount column, keyed by internal note.
    rows = []
    for st in ("BS", "IS", "CF", "EQ"):
        cells = golden["statements"].get(st, [])
        # main amount column = the smallest col index mapped to this year
        year_cols = [
            c["col"] for c in cells if c["period"] == year and not c["ref_error"]
        ]
        main_col = min(year_cols) if year_cols else None
        seen = set()
        for c in cells:
            if c["period"] != year or c["col"] != main_col:
                continue
            note = c["internal_note"] or c["printed_note"]
            if not note or note in seen:
                continue
            seen.add(note)
            official = c["value"] if not c["ref_error"] else None
            built = totals.get(st, {}).get(note)
            status = classify(built, official)
            rows.append(
                {
                    "statement": st,
                    "note": note,
                    "printed": c["printed_note"],
                    "built": built,
                    "official": official,
                    "status": status,
                    "cell": c["cell"],
                }
            )
    matched = sum(1 for r in rows if r["status"] == "MATCH")
    stmt_numeric = sum(1 for r in rows if r["official"] is not None)
    note_numeric = sum(1 for c in golden["note_cells"] if not c["ref_error"])
    ref_errors = golden["counts"]["ref_errors"]
    total_numeric = stmt_numeric + note_numeric
    return {
        "year": year,
        "rows": rows,
        "statement_matched": matched,
        "statement_numeric": stmt_numeric,
        "note_table_numeric": note_numeric,
        "note_table_matched": 0,
        "total_numeric": total_numeric,
        "total_matched": matched,
        "ref_errors": ref_errors,
        "headline_pct": round(100.0 * matched / total_numeric, 2)
        if total_numeric
        else 0.0,
        "source_sha256": golden["source_sha256"],
    }


def write_report(m: dict) -> Path:
    out = ROOT / "docs" / "golden" / f"MATRIX_{m['year']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    by_status: dict[str, int] = defaultdict(int)
    for r in m["rows"]:
        by_status[r["status"]] += 1
    lines = [
        f"# Golden Matrix — {m['year']}",
        "",
        "> Booklet 3 §6. Headline = matched numeric cells ÷ total numeric cells (excl. `#REF!`).",
        f"> Source SHA-256: `{m['source_sha256']}`. Generated by `tools/golden_matrix.py --year {m['year']}`.",
        "",
        f"## Headline: **{m['total_matched']} / {m['total_numeric']} = {m['headline_pct']}%**",
        "",
        f"- Statement cells matched: {m['statement_matched']} / {m['statement_numeric']}",
        f"- Note-table cells: {m['note_table_matched']} / {m['note_table_numeric']} (MISSING_ENGINE — note engines land P2+)",
        f"- `#REF!` cells excluded (REF_ERROR): {m['ref_errors']}",
        "",
        "## Statement cells (current period)",
        "",
        "| Statement | Note (printed) | Built (M) | Official (M) | Status | Cell |",
        "|---|---|---|---|---|---|",
    ]
    for r in m["rows"]:
        lines.append(
            f"| {r['statement']} | {r['note']} ({r['printed']}) | {r['built']} | "
            f"{r['official']} | {r['status']} | {r['cell']} |"
        )
    lines += ["", "## Status counts (statement cells)", ""]
    for k in (
        "MATCH",
        "SIGN_ONLY",
        "ROUND",
        "VALUE_DIFF",
        "MISSING_ENGINE",
        "MISSING_OFFICIAL",
    ):
        lines.append(f"- {k}: {by_status.get(k, 0)}")
    lines += [
        "",
        "## Interpretation",
        "",
        "The engine currently produces BS/IS note totals only. CF/EQ render 0 lines and no",
        "note tables are produced, so all note-table cells are MISSING_ENGINE. This is the",
        "honest P0 baseline; B1-02 (rounding) + B1-03 (adjustment layer) target IS 6/6, and",
        "the K1–K9 note engines (P2+) fill the note-table cells. No tolerance is applied:",
        "ROUND/SIGN_ONLY are classified, not passed.",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--year", type=int, required=True)
    args = ap.parse_args()
    m = build_matrix(args.year)
    out = write_report(m)
    print(
        f"{args.year}: headline {m['total_matched']}/{m['total_numeric']} = {m['headline_pct']}% "
        f"| statement {m['statement_matched']}/{m['statement_numeric']} | report {out.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
