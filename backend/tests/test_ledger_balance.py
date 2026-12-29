"""D-01/D-03 acceptance: LedgerBalance persistence with exact integer rial.

Proves a small-sample import stores and reads exact Decimal values, aggregates
duplicate accounts, persists money as BIGINT integers (no float), and that the
migration upgrades and downgrades cleanly (P-11).
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from aram_backend.ingestion import register_source_document
from aram_backend.ledger_parser import parse_general_ledger
from aram_backend.models import Company, FiscalYear, LedgerBalance
from aram_backend.services.ledger_import import import_ledger_balances

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"

HEADERS = [
    "حساب",
    "kol",
    "ACCOUNT_NAME",
    "year",
    "نوع",
    "T1_CODE",
    "T2_CODE",
    "T3_CODE",
    "T4_CODE",
    "OPENING",
    "Debit",
    "Credit",
    "CLOSING",
]


def _ledger_bytes(*rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "Source"
    ws.append(["source ledger"])
    ws.append(HEADERS)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _row(code, kol, opening=0, debit=0, credit=0, closing=0, name="حساب نمونه"):
    return [code, kol, name, 1404, "O", None, None, None, None, opening, debit, credit, closing]


def _make_year(session):
    company = Company(code="C1", name="شرکت نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    return year


def _import(session, year, content):
    doc = register_source_document(
        session,
        year_id=year.id,
        filename="ledger.xlsx",
        document_type="general_ledger",
        content=content,
    )
    records = list(parse_general_ledger(content))
    count = import_ledger_balances(
        session, year_id=year.id, source_document_id=doc.id, records=records
    )
    session.commit()
    return count


class TestLedgerBalanceImport:
    def test_small_sample_exact_roundtrip(self, session):
        year = _make_year(session)
        content = _ledger_bytes(_row("8348", "14", opening=100, debit=50, credit=20, closing=130))
        count = _import(session, year, content)
        assert count == 1
        balance = session.query(LedgerBalance).filter_by(year_id=year.id).one()
        assert balance.account_full_code == "148348"
        assert balance.general_code == "14"
        assert balance.subsidiary_code == "8348"
        assert balance.opening == Decimal(100)
        assert balance.debit == Decimal(50)
        assert balance.credit == Decimal(20)
        assert balance.closing == Decimal(130)
        assert all(
            isinstance(getattr(balance, f), Decimal)
            for f in ("opening", "debit", "credit", "closing")
        )

    def test_source_extension_metadata_roundtrips_without_becoming_detail5(self, session):
        year = _make_year(session)
        content = _ledger_bytes(_row("8348", "14", debit=100, closing=100))
        doc = register_source_document(
            session,
            year_id=year.id,
            filename="ledger-with-extra.xlsx",
            document_type="general_ledger",
            content=content,
        )
        [record] = parse_general_ledger(content)
        record = replace(
            record,
            source_extensions=(("AA", "unlabelled source value", None),),
            source_columns=("10", "note", "subnote"),
            period_turnover=Decimal("9007199254740993"),
            source_formulas=(("Z", "SUM(T3:T4)", "100000000", None, None, None),),
        )
        import_ledger_balances(
            session,
            year_id=year.id,
            source_document_id=doc.id,
            records=[record],
        )
        session.commit()
        balance = session.query(LedgerBalance).filter_by(year_id=year.id).one()
        assert balance.source_extensions_json == [
            {"column": "AA", "value": "unlabelled source value", "formula": None}
        ]
        assert balance.detail5_code == ""
        assert balance.detail5_name == ""
        assert balance.source_columns_json == ["10", "note", "subnote"]
        assert balance.period_turnover == Decimal("9007199254740993")
        assert balance.source_formulas_json == [
            {
                "column": "Z",
                "formula": "SUM(T3:T4)",
                "cached_value": "100000000",
                "formula_type": None,
                "shared_index": None,
                "reference": None,
            }
        ]

    def test_large_rial_no_silent_rounding(self, session):
        # Insert via the ORM (bypassing Excel's own float64 cell storage, which
        # cannot represent integers above 2**53). This proves the D-03 fix: the
        # Rial BIGINT column stores large rial exactly, unlike Numeric-on-SQLite.
        year = _make_year(session)
        doc = register_source_document(
            session,
            year_id=year.id,
            filename="l.xlsx",
            document_type="general_ledger",
            content=_ledger_bytes(_row("8348", "14")),
        )
        big = Decimal("10823163409740108")  # > 2**53, the canonical total debit
        session.add(
            LedgerBalance(
                year_id=year.id,
                source_document_id=doc.id,
                source_sheet="Source",
                source_row=3,
                account_full_code="148348",
                general_code="14",
                subsidiary_code="8348",
                account_name="x",
                debit=big,
                credit=big,
            )
        )
        session.commit()
        balance = session.query(LedgerBalance).filter_by(year_id=year.id).one()
        assert balance.debit == big
        # Raw column value must be an integer (BIGINT), not a float.
        raw = session.execute(text("SELECT debit FROM ledger_balances")).scalar_one()
        assert isinstance(raw, int)
        assert raw == int(big)

    def test_duplicate_accounts_stored_raw_and_aggregated_in_service(self, session):
        # D3/P-01: raw rows are preserved (one per source row); aggregation is a
        # compute-layer concern, never done on import.
        from aram_backend.services.ledger_aggregate import aggregate_by_account

        year = _make_year(session)
        content = _ledger_bytes(
            _row("8348", "14", debit=100, closing=100),
            _row("8348", "14", debit=200, closing=200),
        )
        count = _import(session, year, content)
        assert count == 2  # two raw rows, NOT collapsed
        rows = (
            session.query(LedgerBalance)
            .filter_by(year_id=year.id)
            .order_by(LedgerBalance.source_row)
            .all()
        )
        assert [r.source_row for r in rows] == [3, 4]
        assert [r.debit for r in rows] == [Decimal(100), Decimal(200)]
        # Aggregation happens in the service layer.
        totals = aggregate_by_account(session, year.id)
        assert totals["148348"].debit == Decimal(300)
        assert totals["148348"].closing == Decimal(300)
        assert totals["148348"].row_count == 2

    def test_uniqueness_per_import_version(self, session):
        year = _make_year(session)
        content = _ledger_bytes(_row("8348", "14"))
        _import(session, year, content)
        # Re-importing the same version conflicts; a new version is allowed.
        doc = session.query(LedgerBalance).first().source_document_id
        records = list(parse_general_ledger(content))
        with pytest.raises(IntegrityError):
            import_ledger_balances(
                session,
                year_id=year.id,
                source_document_id=doc,
                records=records,
                import_version=1,
            )
        session.rollback()


class TestMigrationRoundTrip:
    def test_upgrade_downgrade_clean(self, tmp_path):
        db = tmp_path / "mig.db"
        env = {**os.environ, "ARAM_DATABASE_URL": f"sqlite:///{db}"}
        up = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
        )
        assert up.returncode == 0, up.stderr
        # ledger_balances exists and mapped_total is BIGINT after upgrade.
        import sqlite3

        con = sqlite3.connect(db)
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "ledger_balances" in tables
        cols = {r[1]: r[2] for r in con.execute("PRAGMA table_info(statement_lines)")}
        assert cols["mapped_total"].upper() in ("BIGINT", "INTEGER")
        con.close()
        down = subprocess.run(
            [sys.executable, "-m", "alembic", "downgrade", "base"],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
        )
        assert down.returncode == 0, down.stderr
        con = sqlite3.connect(db)
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "ledger_balances" not in tables
        con.close()
