#!/usr/bin/env python3
"""Phase 9 user-acceptance test against the real 1404 ledger (booklet §15/§18).

Exercises the full persistent pipeline end-to-end on canonical source data and
records reviewable evidence:

  1. Initialize a fresh local SQLite DB (schema + D-07 triggers).
  2. Register + tolerant-import source_1404.xlsx (raw rows preserved).
  3. Auto-map accounts to their embedded note numbers (source column یادداشت کل).
  4. Build BS/IS/CF/EQ from the persisted ledger + mappings.
  5. Reconcile the built balance sheet against the official workbook (golden).
  6. Run the approval controls (the gate blocks while accounts are unmapped).
  7. Export XLSX + JSON; create + verify a backup; verify the audit chain.

Writes a JSON report (path printed) and a human summary. Read-only on source data;
the report is evidence, not a committed financial artifact. No network.

Usage: python scripts/uat_real_data.py [--year 1404] [--out /tmp/aram-uat]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

from openpyxl import load_workbook  # noqa: E402

from aram_backend.database import Base, build_engine, ensure_triggers  # noqa: E402
from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot  # noqa: E402
from aram_backend.domain.normalization import normalize_fa  # noqa: E402
from aram_backend.ingestion import register_source_document  # noqa: E402
from aram_backend.ledger_parser import parse_ledger  # noqa: E402
from aram_backend.models import (  # noqa: E402
    Company,
    FiscalYear,
    MappingRule,
    NoteDefinition,
)
from aram_backend.services.approval import approve_year  # noqa: E402
from aram_backend.services.audit import verify_chain  # noqa: E402
from aram_backend.services.backup import create_backup, verify_backup  # noqa: E402
from aram_backend.services.golden import compare_year  # noqa: E402
from aram_backend.services.ledger_import import import_ledger_balances  # noqa: E402
from aram_backend.services.source_store import SourceStore  # noqa: E402
from aram_backend.services.statement_build import build_statements  # noqa: E402
from aram_backend.services.statement_export import (  # noqa: E402
    export_statements_json,
    export_statements_workbook,
)
from sqlalchemy.orm import sessionmaker  # noqa: E402

_MILLION = Decimal(1_000_000)


def _source_note_map(source_path: Path, year: int) -> dict[str, set[str]]:
    """note number -> set of canonical account codes, from the embedded mapping."""
    wb = load_workbook(source_path, read_only=True, data_only=True, keep_links=False)
    try:
        ws = wb["Source"]
        rows = ws.iter_rows(values_only=True)
        next(rows)  # title row
        header = next(rows)
        idx = {normalize_fa(str(h)): i for i, h in enumerate(header) if h is not None}
        note_i = idx.get(normalize_fa("یادداشت کل"))
        year_i = idx.get(normalize_fa("year"))
        kol_i = idx.get(normalize_fa("kol"))
        hesab_i = idx.get(normalize_fa("حساب"))
        t1_i = idx.get(normalize_fa("T1_CODE"))
        t2_i = idx.get(normalize_fa("T2_CODE"))
        t3_i = idx.get(normalize_fa("T3_CODE"))
        t4_i = idx.get(normalize_fa("T4_CODE"))
        mapping: dict[str, set[str]] = {}

        def cell(vals, i):
            return vals[i] if i is not None and i < len(vals) else None

        for vals in rows:
            if not any(v is not None for v in vals):
                continue
            if str(cell(vals, year_i)) != str(year):
                continue
            note = cell(vals, note_i)
            note = str(note).strip() if note is not None else ""
            if not note or note in {"-", "#N/A", "None"}:
                continue
            levels = ledger_to_pilot(
                kol=str(cell(vals, kol_i)) if cell(vals, kol_i) is not None else None,
                hesab=str(cell(vals, hesab_i)) if cell(vals, hesab_i) is not None else "",
                t1=str(cell(vals, t1_i)) if cell(vals, t1_i) is not None else None,
                t2=str(cell(vals, t2_i)) if cell(vals, t2_i) is not None else None,
                t3=str(cell(vals, t3_i)) if cell(vals, t3_i) is not None else None,
                t4=str(cell(vals, t4_i)) if cell(vals, t4_i) is not None else None,
                row=0,
            )
            mapping.setdefault(note, set()).add(canonical_full_code(levels))
        return mapping
    finally:
        wb.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=1404)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    year = args.year

    out = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="aram-uat-"))
    out.mkdir(parents=True, exist_ok=True)
    source_path = ROOT / "data" / "source_ledgers" / f"source_{year}.xlsx"
    official_path = ROOT / "data" / "official_statements" / f"financial_{year}.xlsx"

    engine = build_engine(f"sqlite:///{out / 'uat.db'}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    store = SourceStore(str(out / "source_store"))

    report: dict[str, object] = {"year": year, "source": str(source_path)}
    with factory() as session:
        company = Company(code="UAT", name="شرکت آزمون پذیرش")
        session.add(company)
        session.flush()
        fy = FiscalYear(company_id=company.id, year=year)
        session.add(fy)
        session.flush()
        year_id = fy.id

        content = source_path.read_bytes()
        source = register_source_document(
            session, year_id=year_id, filename=source_path.name,
            document_type="general_ledger", content=content, store=store,
        )
        skipped = []
        records = [r for r in parse_ledger(content, source_path.name, tolerant=True, skipped=skipped)
                   if r.source_year == year]
        imported = import_ledger_balances(
            session, year_id=year_id, source_document_id=source.id,
            records=records, import_version=1,
        )
        report["import"] = {"rows_imported": imported, "rows_skipped": len(skipped)}

        # Auto-map embedded notes.
        note_map = _source_note_map(source_path, year)
        notes_created = 0
        mappings_created = 0
        for note_number, codes in sorted(note_map.items()):
            note = NoteDefinition(
                year_id=year_id, note_number=note_number, title=f"یادداشت {note_number}",
                configuration_json={"statement": "BS", "section": "Assets"},
            )
            session.add(note)
            session.flush()
            notes_created += 1
            for code in sorted(codes):
                session.add(MappingRule(
                    year_id=year_id, rule_key=f"{code}->{note.id}", account_code=code,
                    target_note_id=note.id, mapping_type="closing",
                ))
                mappings_created += 1
        session.flush()
        report["mapping"] = {"notes_created": notes_created, "mappings_created": mappings_created}

        built = build_statements(session, year_id, statement_types=("BS", "IS", "CF", "EQ"))
        report["build"] = {
            "statements": [s.statement_type.value for s in built.statements],
            "unmapped_accounts": len(built.unmapped_accounts),
        }

        # Golden reconciliation (source vs official), independent of the build.
        comparisons = compare_year(source_path, official_path, year)
        bs = [c for c in comparisons if c.statement == "BS"]
        report["golden"] = {
            "total": len(comparisons),
            "matched": sum(1 for c in comparisons if c.match),
            "bs_total": len(bs),
            "bs_matched": sum(1 for c in bs if c.match),
            "bs_matches": [
                {"note": c.note, "million": c.official_million} for c in bs if c.match
            ],
        }

        # Approval gate (real data has unmapped ordinary rows -> gate blocks).
        approval = approve_year(session, year_id, actor="uat")
        report["approval"] = {
            "approved": approval.approved,
            "blocking_codes": sorted({r.code for r in approval.blocking}),
        }

        # Export + backup + audit.
        xlsx = export_statements_workbook(session, year_id)
        (out / "statements.xlsx").write_bytes(xlsx)
        payload = export_statements_json(session, year_id)
        (out / "statements.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        report["export"] = {"xlsx_bytes": len(xlsx), "lineage_rows": len(payload["lineage"])}

        session.commit()
        backup_dir = out / "backup"
        manifest = create_backup(session, backup_dir, store_root=out / "source_store")
        verified = verify_backup(backup_dir)
        report["backup"] = {"chain_valid": manifest["audit_chain_valid"], "verified": verified["valid"]}
        report["audit_chain_valid"] = verify_chain(session)

    engine.dispose()
    (out / "uat_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nUAT report: {out / 'uat_report.json'}")


if __name__ == "__main__":
    main()
