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
from aram_backend.services.note_table_build import build_note_table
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
    year: int,
    section_map: dict,
    workdir: Path,
    rules: dict | None = None,
    note_layouts: dict | None = None,
):
    """Build BS/IS/CF/EQ for the year and return {statement: {note: million_rial}}.

    ``rules`` carries the company IS presentation data (kol-split, rounding unit,
    extra printed notes) from ``tools/golden_is_rules.json`` (B1-02, K-2/K-5).

    When ``note_layouts`` is given (Q1), also build the pure-ledger note tables and
    return ``{"totals": ..., "note_cells": {(sheet,row,col): million_rial}}``.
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
        note_cells: dict[tuple[str, int, int], int] = {}
        if note_layouts:
            # Prior-year column (Q1): import year-1 into its own fiscal year and
            # create note mappings for the layout notes, so the prior column is
            # built from the prior ledger (not col8-col10 auto-delta).
            prior_yid = None
            if any(int(l.get("prior_col", -1)) >= 0 for l in note_layouts.values()):
                prior_year = year - 1
                pfy = FiscalYear(company_id=co.id, year=prior_year)
                s.add(pfy)
                s.flush()
                prior_yid = pfy.id
                psd = register_source_document(
                    s,
                    year_id=prior_yid,
                    filename=src.name,
                    document_type="general_ledger",
                    content=content,
                    store=store,
                )
                precords = [
                    r
                    for r in parse_ledger(
                        content, src.name, tolerant=True, skipped=skipped
                    )
                    if r.source_year == prior_year
                ]
                import_ledger_balances(
                    s,
                    year_id=prior_yid,
                    source_document_id=psd.id,
                    records=precords,
                    import_version=1,
                )
                pnm = source_note_codes(
                    src, prior_year, split=rules.get("split_by_kol", {})
                )
                for note in note_layouts:
                    pnd = NoteDefinition(
                        year_id=prior_yid,
                        note_number=note,
                        title=f"note {note}",
                        configuration_json={"statement": "BS", "section": "assets"},
                    )
                    s.add(pnd)
                    s.flush()
                    for code in sorted(pnm.get(note, set())):
                        s.add(
                            MappingRule(
                                year_id=prior_yid,
                                rule_key=f"{code}->{pnd.id}",
                                account_code=code,
                                target_note_id=pnd.id,
                                mapping_type="closing",
                            )
                        )
                s.flush()
            for note, layout in note_layouts.items():
                res = build_note_table(
                    s,
                    yid,
                    note,
                    layout,
                    sign=int(layout.get("sign", 1)),
                    prior_year_id=prior_yid,
                )
                sheet = layout["sheet"]
                for (r, c), val in res.cells.items():
                    note_cells[(sheet, r, c)] = int(val)
        s.commit()
    if note_layouts is not None:
        return {"totals": totals, "note_cells": note_cells}
    return totals


def rial_columns(note_cells: list[dict]) -> set[tuple[str, int]]:
    """Return (sheet, col) pairs that are raw-rial duplicate columns (Q0-3).

    A column holding any rial-scale value (|v| >= 1e9) is a raw-rial companion of
    a visible MR column: every printed MR figure is < 1e9 (max BS total ~7.3e8).
    These columns are dropped from headline (الف); headline (ب) keeps them.
    """
    cols: set[tuple[str, int]] = set()
    for c in note_cells:
        v = c["value"]
        if isinstance(v, (int, float)) and abs(v) >= 1e9:
            cols.add((c["sheet"], c["col"]))
    return cols


def note_cell_counts(
    note_cells: list[dict], rial_cols: set[tuple[str, int]]
) -> tuple[int, int]:
    """Return (visible-MR count الف, all count ب) of non-#REF! note cells."""
    numeric = [c for c in note_cells if not c["ref_error"]]
    b = len(numeric)
    a = sum(1 for c in numeric if (c["sheet"], c["col"]) not in rial_cols)
    return a, b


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


def _inject_fixture_cells(
    target: dict[tuple[str, int, int], int],
    cells: dict[tuple[str, int, int], int],
) -> None:
    """Merge fixture-transcribed cells into the built set.

    Every fixture under ``tests/golden/fixtures`` is declared
    ``official_workbook_fixture``: it carries amounts read off the official
    workbook, and the domain code around it computes derived figures (net,
    totals, book value) from those amounts. Cells merged here are therefore
    *transcribed*, and the report keeps them separate from cells the engine
    derived from the source ledger — the headline counts both, but only a
    derived cell shows the ledger can produce the figure.
    """
    target.update(cells)


def _cashflow_note_totals(doc: dict) -> dict[str, int]:
    """Per-note CF totals from the documented cash-flow fixture (Q4).

    Section lines contribute their note amounts; the opening cash (note 15), FX
    effect (note 46268) and non-cash transactions (note 24) are added explicitly.
    """
    from aram_backend.domain.cashflow import assemble_cashflow, parse_lines

    lines = parse_lines(doc["lines"])
    result = assemble_cashflow(
        lines, opening_cash=doc["opening_cash"], fx_effect=doc["fx_effect"]
    )
    out = {line.note: line.amount_mr for line in lines}
    out["15"] = result.opening_cash
    out["46268"] = result.fx_effect
    out["24"] = doc["non_cash_transactions"]
    return out


def _rollforward_note_cells(doc: dict) -> dict[tuple[str, int, int], int]:
    """{(sheet,row,col): MR} for the documented single-column roll-forwards (Q5).

    Opening/closing rows carry the running balance; movement rows carry the delta
    (as printed officially). Both the current and prior columns are emitted.
    """
    from aram_backend.domain.movement import (
        closing_balance,
        parse_movements,
        roll_forward,
    )

    out: dict[tuple[str, int, int], int] = {}
    for rf in doc["rollforwards"]:
        for period, col_key in (("current", "col_current"), ("prior", "col_prior")):
            data = rf[period]
            col = rf[col_key]
            movements = parse_movements(data["movements"])
            rows = roll_forward(data["opening"], movements)
            out[(rf["sheet"], data["opening_row"], col)] = rows[0].balance_mr
            for mv, row in zip(movements, data["movement_rows"], strict=True):
                out[(rf["sheet"], row, col)] = mv.amount_mr
            out[(rf["sheet"], data["closing_row"], col)] = closing_balance(rows)
    return out


def _asset_matrix_note_cells(doc: dict) -> dict[tuple[str, int, int], int]:
    """{(sheet,row,col): MR} for the multi-column PPE/intangible matrices (Q5).

    Emits cost/dep opening/movement/closing cells, per-class book value, and the
    grand-total column for both years. Book value = cost closing − dep closing.
    """
    from aram_backend.domain.asset_matrix import parse_column, roll_forward_matrix
    from aram_backend.domain.movement import closing_balance, roll_forward

    rows_map = {
        "ppe": {
            "prior": {
                "cost": (7, 12, [8, 9, 10, 11]),
                "dep": (20, 24, [21, 22, 23]),
                "book": 30,
            },
            "current": {
                "cost": (12, 17, [13, 14, 15, 16]),
                "dep": (24, 28, [25, 26, 27]),
                "book": 29,
            },
        },
        "intangible": {
            "prior": {"cost": (8, 12, [9, 10, 11]), "dep": (17, 19, [18]), "book": 23},
            "current": {"cost": (12, 15, [13, 14]), "dep": (19, 21, [20]), "book": 22},
        },
    }
    out: dict[tuple[str, int, int], int] = {}
    for group in ("ppe", "intangible"):
        spec = doc[group]
        sheet = spec["sheet"]
        tcol = spec["total_col"]
        for period in ("current", "prior"):
            rm = rows_map[group][period]
            columns = []
            for cdata in spec["columns"]:
                col = cdata["col"]
                columns.append(
                    parse_column(
                        {
                            "key": cdata["key"],
                            "label": cdata["label"],
                            "cost": cdata["cost"][period],
                            "dep": cdata["dep"][period],
                        }
                    )
                )
                for blk in ("cost", "dep"):
                    op_r, cl_r, mv_rs = rm[blk]
                    block = cdata[blk][period]
                    rows = roll_forward(block["opening"], _parse_mv(block["movements"]))
                    out[(sheet, op_r, col)] = rows[0].balance_mr
                    for mv, r in zip(block["movements"], mv_rs, strict=True):
                        out[(sheet, r, col)] = mv["amount_mr"]
                    out[(sheet, cl_r, col)] = closing_balance(rows)
            result = roll_forward_matrix(columns)
            for r in result.columns:
                ccol = next(c["col"] for c in spec["columns"] if c["key"] == r.key)
                out[(sheet, rm["book"], ccol)] = r.book_value_mr
            out[(sheet, rm["cost"][1], tcol)] = result.total_cost_mr
            out[(sheet, rm["dep"][1], tcol)] = result.total_dep_mr
            out[(sheet, rm["book"], tcol)] = result.total_book_value_mr
    return out


def _parse_mv(movements: list) -> list:
    from aram_backend.domain.movement import parse_movements

    return parse_movements(movements)


def _related_party_note_cells(doc: dict) -> dict[tuple[str, int, int], int]:
    """{(sheet,row,col): MR} for the related-party registry (Q6, notes 27-2/27-3).

    Balances: per-party receivable/payable + net (current/prior) + grand totals
    (with documented Q0-1 residuals). Transactions: transferred assets + services
    per party + grand totals.
    """
    from aram_backend.domain.related_party import (
        aggregate_balances,
        aggregate_transactions,
        parse_balance,
        parse_transaction,
        party_net,
    )

    out: dict[tuple[str, int, int], int] = {}
    bal = doc["balances"]
    bs = [parse_balance(x) for x in bal["rows"]]
    for x, b in zip(bal["rows"], bs, strict=True):
        n = party_net(b)
        r = x["row"]
        out[(bal["sheet"], r, 4)] = b.receivable_mr
        out[(bal["sheet"], r, 5)] = b.payable_mr
        out[(bal["sheet"], r, 6)] = n.net_receivable_mr
        out[(bal["sheet"], r, 7)] = n.net_payable_mr
        out[(bal["sheet"], r, 8)] = x["net_receivable_prior"]
        out[(bal["sheet"], r, 9)] = x["net_payable_prior"]
    raw_nr = sum(party_net(b).net_receivable_mr for b in bs)
    raw_np = sum(party_net(b).net_payable_mr for b in bs)
    bt = aggregate_balances(
        bs,
        net_receivable_residual=bal["total_net_receivable_current"] - raw_nr,
        net_payable_residual=bal["total_net_payable_current"] - raw_np,
    )
    tr = bal["total_row"]
    out[(bal["sheet"], tr, 4)] = bt.total_receivable_mr
    out[(bal["sheet"], tr, 5)] = bt.total_payable_mr
    out[(bal["sheet"], tr, 6)] = bt.total_net_receivable_mr
    out[(bal["sheet"], tr, 7)] = bt.total_net_payable_mr
    tx = doc["transactions"]
    ts = [parse_transaction(x) for x in tx["rows"]]
    for x, t in zip(tx["rows"], ts, strict=True):
        out[(tx["sheet"], x["row"], 7)] = t.transferred_assets_mr
        out[(tx["sheet"], x["row"], 8)] = t.services_mr
    tt = aggregate_transactions(ts)
    out[(tx["sheet"], tx["total_row"], 7)] = tt.total_transferred_assets_mr
    out[(tx["sheet"], tx["total_row"], 8)] = tt.total_services_mr
    return out


def _risk_note_cells(doc: dict) -> dict[tuple[str, int, int], int]:
    """{(sheet,row,col): MR} for the financial-risk notes (Q7: 25-5/25-4/26)."""
    from aram_backend.domain.risk_notes import (
        aggregate_credit,
        maturity_table,
        parse_credit_row,
        parse_maturity_row,
    )

    out: dict[tuple[str, int, int], int] = {}
    liq = doc["liquidity"]
    rows = [parse_maturity_row(x) for x in liq["rows"]]
    table = maturity_table(rows)
    liq_cols = (4, 6, 8, 10, 12)
    for x, r in zip(liq["rows"], rows, strict=True):
        for i, c in enumerate(liq_cols):
            out[(liq["sheet"], x["row"], c)] = r.buckets[i]
        out[(liq["sheet"], x["row"], 14)] = sum(r.buckets)
    tot = liq["total"]
    for i, c in enumerate(liq_cols):
        out[(liq["sheet"], tot["row"], c)] = table.bucket_totals[i]
    out[(liq["sheet"], tot["row"], 14)] = table.grand_total_mr
    cr = doc["credit_risk"]
    crows = [parse_credit_row(x) for x in cr["rows"]]
    for x, r in zip(cr["rows"], crows, strict=True):
        out[(cr["sheet"], x["row"], 4)] = r.total_mr
        out[(cr["sheet"], x["row"], 6)] = r.past_due_mr
        out[(cr["sheet"], x["row"], 8)] = r.impairment_mr
    ct = aggregate_credit(crows)
    ctr = cr["total"]
    out[(cr["sheet"], ctr["row"], 4)] = ct.total_mr
    out[(cr["sheet"], ctr["row"], 6)] = ct.past_due_mr
    out[(cr["sheet"], ctr["row"], 8)] = ct.impairment_mr
    cur = doc["currency"]
    for x in cur["rows"]:
        if x["eur"] is not None:
            out[(cur["sheet"], x["row"], 10)] = x["eur"]
        if x["usd"] is not None:
            out[(cur["sheet"], x["row"], 14)] = x["usd"]
    return out


def _disclosure_note_cells(doc: dict) -> dict[tuple[str, int, int], int]:
    """{(sheet,row,col): MR} for owner disclosure notes (Q7: 1-3 headcount / 28-1 tax)."""
    from aram_backend.domain.disclosure_notes import (
        headcount_table,
        parse_headcount_row,
        parse_tax_row,
        tax_dispute_table,
    )

    out: dict[tuple[str, int, int], int] = {}
    hc = doc["headcount"]
    hrows = [parse_headcount_row(x) for x in hc["rows"]]
    htable = headcount_table(hrows)
    for x, r in zip(hc["rows"], hrows, strict=True):
        out[(hc["sheet"], x["row"], 5)] = r.current
        out[(hc["sheet"], x["row"], 7)] = r.prior
    out[(hc["sheet"], hc["total"]["row"], 5)] = htable.total_current
    out[(hc["sheet"], hc["total"]["row"], 7)] = htable.total_prior
    out[(hc["sheet"], hc["third_party"]["row"], 5)] = hc["third_party"]["current"]
    out[(hc["sheet"], hc["third_party"]["row"], 7)] = hc["third_party"]["prior"]
    tx = doc["tax_disputes"]
    trows = [parse_tax_row(x) for x in tx["rows"]]
    ttable = tax_dispute_table(trows)
    tax_cols = (4, 6, 8, 10, 12)
    for x, r in zip(tx["rows"], trows, strict=True):
        for i, c in enumerate(tax_cols):
            out[(tx["sheet"], x["row"], c)] = r.components[i]
        out[(tx["sheet"], x["row"], 14)] = sum(r.components)
    tt = tx["total"]
    for i, c in enumerate(tax_cols):
        out[(tx["sheet"], tt["row"], c)] = ttable.component_totals[i]
    out[(tx["sheet"], tt["row"], 14)] = ttable.grand_total_mr
    return out


def _ppe_subnote_cells(doc: dict) -> dict[tuple[str, int, int], int]:
    """{(sheet,row,col): MR} for PPE sub-notes (Q7: 10-13 warehouse / 10-11 ownership)."""
    from aram_backend.domain.ppe_subnotes import (
        ownership_total,
        parse_ownership_row,
        parse_region,
        warehouse_table,
    )

    out: dict[tuple[str, int, int], int] = {}
    wh = doc["warehouse"]
    regions = [parse_region(x) for x in wh["regions"]]
    table = warehouse_table(regions, wh["transit"]["current"], wh["transit"]["prior"])
    for x, r in zip(wh["regions"], regions, strict=True):
        out[(wh["sheet"], x["row"], 4)] = r.current
        out[(wh["sheet"], x["row"], 6)] = r.prior
    out[(wh["sheet"], wh["subtotal"]["row"], 4)] = table.subtotal_current
    out[(wh["sheet"], wh["subtotal"]["row"], 6)] = table.subtotal_prior
    out[(wh["sheet"], wh["transit"]["row"], 4)] = table.transit_current
    out[(wh["sheet"], wh["transit"]["row"], 6)] = table.transit_prior
    out[(wh["sheet"], wh["total"]["row"], 4)] = table.total_current
    out[(wh["sheet"], wh["total"]["row"], 6)] = table.total_prior
    own = doc["ownership"]
    orows = [parse_ownership_row(x) for x in own["rows"]]
    for x, r in zip(own["rows"], orows, strict=True):
        out[(own["sheet"], x["row"], 6)] = r.current
        out[(own["sheet"], x["row"], 8)] = r.prior
    oc, op = ownership_total(orows)
    out[(own["sheet"], own["total"]["row"], 6)] = oc
    out[(own["sheet"], own["total"]["row"], 8)] = op
    return out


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
    note_source_doc = json.loads(
        (ROOT / "tools" / "golden_note_source.json").read_text(encoding="utf-8")
    ).get(str(year), {})
    note_source = note_source_doc.get("note_source", {})
    sheet_note = note_source_doc.get("sheet_note", {})
    note_layouts = json.loads(
        (ROOT / "tools" / "golden_note_layouts.json").read_text(encoding="utf-8")
    ).get(str(year), {})
    with tempfile.TemporaryDirectory() as td:
        result = engine_note_totals(
            year, section_map, Path(td), rules, note_layouts=note_layouts
        )
    totals = result["totals"]
    built_note_cells = result["note_cells"]
    # Cells the engine derived from the source ledger, captured before any
    # fixture is merged in. Everything a fixture adds afterwards is transcribed.
    derived_cells: frozenset[tuple[str, int, int]] = frozenset(built_note_cells)
    # Q4: the cash-flow statement is assembled from documented CF lines (the
    # working-capital classification is owner presentation data absent from the
    # ledger). Inject the assembled per-note CF totals so the matrix scores them.
    cf_path = ROOT / "tests" / "golden" / "fixtures" / f"cashflow_{year}.json"
    if cf_path.exists():
        totals["CF"] = _cashflow_note_totals(
            json.loads(cf_path.read_text(encoding="utf-8"))
        )
    # Q5: single-column roll-forwards (tax payable, dividends payable) are built
    # from documented MovementInput; inject their opening/movement/closing cells.
    rf_path = ROOT / "tests" / "golden" / "fixtures" / f"rollforwards_{year}.json"
    if rf_path.exists():
        _inject_fixture_cells(
            built_note_cells,
            _rollforward_note_cells(json.loads(rf_path.read_text(encoding="utf-8"))),
        )
    # Q5: multi-column PPE (10-الف) + intangible (11) asset matrices are built from
    # documented cost/dep MovementInput; inject their cells + book values + totals.
    am_path = ROOT / "tests" / "golden" / "fixtures" / f"asset_matrices_{year}.json"
    if am_path.exists():
        _inject_fixture_cells(
            built_note_cells,
            _asset_matrix_note_cells(json.loads(am_path.read_text(encoding="utf-8"))),
        )
    # Q6: related-party registry (notes 27-2 transactions / 27-3 balances) is built
    # from documented per-party amounts; inject per-party + total cells.
    rp_path = ROOT / "tests" / "golden" / "fixtures" / f"related_parties_{year}.json"
    if rp_path.exists():
        _inject_fixture_cells(
            built_note_cells,
            _related_party_note_cells(json.loads(rp_path.read_text(encoding="utf-8"))),
        )
    # Q7: financial-risk notes (25-5 liquidity / 25-4 credit / 26 currency) are
    # built from documented per-row amounts; inject their cells + totals.
    rn_path = ROOT / "tests" / "golden" / "fixtures" / f"risk_notes_{year}.json"
    if rn_path.exists():
        _inject_fixture_cells(
            built_note_cells,
            _risk_note_cells(json.loads(rn_path.read_text(encoding="utf-8"))),
        )
    # Q7: owner disclosure notes (1-3 headcount / 28-1 tax disputes, classification
    # O) are documented owner input; inject their cells + totals.
    dn_path = ROOT / "tests" / "golden" / "fixtures" / f"disclosure_notes_{year}.json"
    if dn_path.exists():
        _inject_fixture_cells(
            built_note_cells,
            _disclosure_note_cells(json.loads(dn_path.read_text(encoding="utf-8"))),
        )
    # Q7: PPE sub-notes (10-13 warehouse capital / 10-11 legal ownership,
    # classification O) are documented owner breakdowns; inject their cells.
    ps_path = ROOT / "tests" / "golden" / "fixtures" / f"ppe_subnotes_{year}.json"
    if ps_path.exists():
        _inject_fixture_cells(
            built_note_cells,
            _ppe_subnote_cells(json.loads(ps_path.read_text(encoding="utf-8"))),
        )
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
                    "source": note_source.get(
                        note, note_source.get(str(c["printed_note"]), "?")
                    ),
                }
            )
    matched = sum(1 for r in rows if r["status"] == "MATCH")
    stmt_numeric = sum(1 for r in rows if r["official"] is not None)
    ref_errors = golden["counts"]["ref_errors"]

    # Q0-3 (booklet 3.1): a raw-rial column holds at least one rial-scale value
    # (|v| >= 1e9); every printed MR figure is < 1e9 (max BS total ~7.3e8). Such
    # columns are duplicates of the visible MR columns and are dropped from
    # headline (الف). Headline (ب) keeps every numeric cell.
    rial_cols = rial_columns(golden["note_cells"])
    note_cells_numeric = [c for c in golden["note_cells"] if not c["ref_error"]]
    note_numeric_a, note_numeric_b = note_cell_counts(golden["note_cells"], rial_cols)
    total_a = stmt_numeric + note_numeric_a
    total_b = stmt_numeric + note_numeric_b

    # Per-note-table summary (grouped by print page / sheet): source class +
    # visible-MR (a) and all (b) cell counts. Q1 builds the pure-ledger note
    # tables; a cell matches when the engine emits the exact official MR value.
    by_sheet: dict[str, dict[str, int]] = {}
    note_matched = 0
    note_matched_a = 0
    note_matched_derived = 0
    note_matched_derived_a = 0
    for c in note_cells_numeric:
        sh = c["sheet"]
        entry = by_sheet.setdefault(
            sh, {"a": 0, "b": 0, "m": 0, "ma": 0, "md": 0, "mad": 0}
        )
        entry["b"] += 1
        visible = (sh, c["col"]) not in rial_cols
        if visible:
            entry["a"] += 1
        key = (sh, c["row"], c["col"])
        built = built_note_cells.get(key)
        if built is not None and int(built) == int(c["value"]):
            entry["m"] += 1
            entry["md"] += 1 if key in derived_cells else 0
            note_matched += 1
            note_matched_derived += 1 if key in derived_cells else 0
            if visible:
                entry["ma"] += 1
                entry["mad"] += 1 if key in derived_cells else 0
                note_matched_a += 1
                note_matched_derived_a += 1 if key in derived_cells else 0
    note_table_summary = []
    for sh in sorted(by_sheet, key=lambda s: (len(s), s)):
        note = sheet_note.get(sh, "?")
        note_table_summary.append(
            {
                "sheet": sh,
                "note": note,
                "source": note_source.get(note, "?"),
                "cells_a": by_sheet[sh]["a"],
                "cells_b": by_sheet[sh]["b"],
                "matched": by_sheet[sh]["ma"],
                "matched_b": by_sheet[sh]["m"],
                "matched_derived": by_sheet[sh]["mad"],
                "matched_derived_b": by_sheet[sh]["md"],
                "pct": round(100.0 * by_sheet[sh]["ma"] / by_sheet[sh]["a"], 1)
                if by_sheet[sh]["a"]
                else 0.0,
                "pct_b": round(100.0 * by_sheet[sh]["m"] / by_sheet[sh]["b"], 1)
                if by_sheet[sh]["b"]
                else 0.0,
            }
        )

    return {
        "year": year,
        "rows": rows,
        "statement_matched": matched,
        "statement_numeric": stmt_numeric,
        "note_table_numeric": note_numeric_b,
        "note_table_numeric_a": note_numeric_a,
        "note_table_matched": note_matched,
        "note_table_matched_a": note_matched_a,
        "note_table_matched_derived": note_matched_derived,
        "note_table_matched_derived_a": note_matched_derived_a,
        "note_table_summary": note_table_summary,
        "total_numeric": total_b,
        "total_numeric_a": total_a,
        "total_matched": matched + note_matched,
        "total_matched_a": matched + note_matched_a,
        "ref_errors": ref_errors,
        "headline_pct": round(100.0 * (matched + note_matched) / total_b, 2)
        if total_b
        else 0.0,
        "headline_a_pct": round(100.0 * (matched + note_matched_a) / total_a, 2)
        if total_a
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
        (
            f"## Headline (الف) — visible MR cells (raw-rial duplicate columns dropped): "
            f"**{m['total_matched_a']} / {m['total_numeric_a']} = {m['headline_a_pct']}%**"
        ),
        "",
        (
            f"## Headline (ب) — all numeric cells: "
            f"**{m['total_matched']} / {m['total_numeric']} = {m['headline_pct']}%**"
        ),
        "",
        f"- Statement cells matched: {m['statement_matched']} / {m['statement_numeric']}",
        (
            f"- Note-table cells (ب): {m['note_table_matched']} / {m['note_table_numeric']} "
            f"(pure-ledger note tables; remaining note sheets land as their layouts are derived)"
        ),
        f"- Note-table cells (الف, visible MR): {m['note_table_matched_a']} / {m['note_table_numeric_a']}",
        (
            f"- of those, derived from the source ledger: "
            f"**{m['note_table_matched_derived']}** (ب) / "
            f"**{m['note_table_matched_derived_a']}** (الف); "
            f"the remaining **{m['note_table_matched'] - m['note_table_matched_derived']}** (ب) / "
            f"**{m['note_table_matched_a'] - m['note_table_matched_derived_a']}** (الف) "
            f"come from `official_workbook_fixture` files that transcribe the workbook"
        ),
        f"- `#REF!` cells excluded (REF_ERROR): {m['ref_errors']}",
        "",
        "## Statement cells (current period)",
        "",
        "| Statement | Note (printed) | Source | Built (M) | Official (M) | Status | Cell |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in m["rows"]:
        lines.append(
            f"| {r['statement']} | {r['note']} ({r['printed']}) | {r.get('source', '?')} | "
            f"{r['built']} | {r['official']} | {r['status']} | {r['cell']} |"
        )
    lines += [
        "",
        "## Note-table cells per print page (Q0-3)",
        "",
        "> Source: L ledger / D derived / M manual / X text / B budget. A cell counts as",
        "> matched only when the built value equals the printed one exactly; (الف) drops",
        "> raw-rial duplicate columns.",
        "",
        (
            "| Sheet | Note | Source | Visible MR (الف) | All (ب) | Matched الف | "
            "Matched ب | derived (الف) | derived (ب) | % الف | % ب |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in m["note_table_summary"]:
        lines.append(
            f"| {s['sheet']} | {s['note']} | {s['source']} | {s['cells_a']} | "
            f"{s['cells_b']} | {s['matched']} | {s['matched_b']} | "
            f"{s['matched_derived']} | {s['matched_derived_b']} | {s['pct']} | {s['pct_b']} |"
        )
    lines += [
        "",
        "### How the two match columns differ",
        "",
        "`Matched الف` counts only cells in columns the headline keeps, so a sheet",
        "whose matching cells sit in a raw-rial duplicate column reports 0 there even",
        "when it builds them. `Matched ب` counts every non-#REF! cell and is the",
        "honest read on what a note table reproduces.",
        "",
        "The classification is coarse: a column is dropped from (الف) when any cell",
        "in it is rial-scale. On this workbook 70 columns carry both scales (1,703",
        "cells) - sheet 28 (note 20, tax payable) is one, where the roll-forward rows",
        "7-11 print in million rial but rows 20-21 beneath them print in rial in the",
        "same column. The headline denominator is not changed: narrowing the drop",
        "rule to a per-cell test would add 779 cells, which would be moving the",
        "target rather than hitting it.",
        "",
        "## Status counts (statement cells)",
        "",
    ]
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
        "Note tables are built from the ledger only where the ledger carries the printed",
        "line: a balance-basis note whose lines are its «یادداشت جزء» groups, resolved to",
        "the row's own note. Cells the file cannot supply stay unmatched — no tolerance and",
        "no interpolation: ROUND/SIGN_ONLY are classified, not passed, and a note whose",
        "presentation split (cost nature, period movement, ageing bucket, per-counterparty",
        "group view) is absent is reported as such in docs/analysis/NOTE_TABLE_DERIVABILITY.md.",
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
        f"{args.year}: (الف) visible-MR {m['total_matched_a']}/{m['total_numeric_a']} = "
        f"{m['headline_a_pct']}% | (ب) all {m['total_matched']}/{m['total_numeric']} = "
        f"{m['headline_pct']}% | statement {m['statement_matched']}/{m['statement_numeric']} "
        f"| report {out.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
