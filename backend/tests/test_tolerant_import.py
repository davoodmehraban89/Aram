"""Tolerant real-ledger import: reclassified rows preserved, anomalies reported.

Proves D3/P-01 (raw rows kept for drill-down) and the Phase-4 statement-balance
capture: empty money cells on reclassified rows become exact zero, the signed
``مانده صورت مالی`` is stored, and a non-numeric money cell is skipped + reported
(fail-loud, never invented).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from aram_backend.ledger_parser import SkippedRow, parse_ledger
from aram_backend.models import LedgerBalance
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.statement_build import build_statements

# Column order matches _FIELDS plus the optional statement-balance column.
_COLUMNS = [
    "حساب",
    "ACCOUNT_NAME",
    "year",
    "نوع",
    "kol",
    "T1_CODE",
    "T2_CODE",
    "T3_CODE",
    "T4_CODE",
    "OPENING",
    "Debit",
    "Credit",
    "CLOSING",
    "مانده صورت مالی",
]


def _row(**fields: str) -> str:
    return ",".join(fields.get(col, "") for col in _COLUMNS)


def _csv(rows: list[str]) -> bytes:
    return ("\n".join([",".join(_COLUMNS), *rows]) + "\n").encode("utf-8")


_BASE = {"حساب": "1101", "ACCOUNT_NAME": "نقد و بانک", "year": "1404", "نوع": "e", "kol": "11"}


def test_reclassified_row_kept_with_statement_balance():
    content = _csv([_row(**_BASE, **{"مانده صورت مالی": "-52400000000000"})])
    skipped: list[SkippedRow] = []
    records = list(parse_ledger(content, "ledger.csv", tolerant=True, skipped=skipped))
    assert len(records) == 1
    rec = records[0]
    assert rec.opening == Decimal(0)
    assert rec.closing == Decimal(0)
    assert rec.statement_balance == Decimal("-52400000000000")
    assert skipped == []


def test_non_numeric_money_row_skipped_and_reported():
    content = _csv([_row(**_BASE, Debit="abc", Credit="0", CLOSING="0", OPENING="0")])
    skipped: list[SkippedRow] = []
    records = list(parse_ledger(content, "ledger.csv", tolerant=True, skipped=skipped))
    assert records == []
    assert len(skipped) == 1
    assert skipped[0].row_number == 2
    assert "Debit" in skipped[0].reason


def test_strict_mode_still_fails_loud():
    content = _csv([_row(**_BASE, **{"مانده صورت مالی": "-52400000000000"})])
    with pytest.raises(ValueError):
        list(parse_ledger(content, "ledger.csv"))


def test_statement_balance_drives_build_and_drilldown(session):
    from aram_backend.models import Company, FiscalYear, MappingRule, NoteDefinition, SourceDocument

    company = Company(code="T1", name="شرکت آزمون")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    year_id = year.id

    content = _csv(
        [
            _row(**_BASE, **{"مانده صورت مالی": "-673740637000000"}),
            _row(
                **{**_BASE, "حساب": "1102"}, OPENING="0", Debit="0", Credit="0", CLOSING="1000000"
            ),
        ]
    )
    records = list(parse_ledger(content, "ledger.csv", tolerant=True))
    src = SourceDocument(
        year_id=year_id, filename="ledger.csv", document_type="general_ledger", file_hash="h" * 64
    )
    session.add(src)
    session.flush()
    import_ledger_balances(
        session, year_id=year_id, source_document_id=src.id, records=records, import_version=1
    )

    note = NoteDefinition(
        year_id=year_id,
        note_number="10",
        title="دارایی‌های جاری",
        configuration_json={"statement": "BS", "section": "Assets"},
    )
    session.add(note)
    session.flush()
    session.add(
        MappingRule(
            year_id=year_id,
            rule_key="111101->n",
            account_code="111101",
            target_note_id=note.id,
            mapping_type="closing",
        )
    )
    session.add(
        MappingRule(
            year_id=year_id,
            rule_key="111102->n",
            account_code="111102",
            target_note_id=note.id,
            mapping_type="closing",
        )
    )
    session.flush()

    result = build_statements(session, year_id, statement_types=("BS",))
    line = result.statements[0].lines[0]
    # ADR-032: the import supplies statement balances, so that column is the
    # statement basis and the ordinary CLOSING row contributes nothing (the old
    # fallback leaked non-statement rows into the official comparison).
    assert line.mapped_total == Decimal("-673740637000000")

    rows = session.query(LedgerBalance).filter_by(year_id=year_id).all()
    assert len(rows) == 2  # raw rows preserved, not aggregated
    reclassified = next(r for r in rows if r.subsidiary_code == "1101")
    assert reclassified.statement_balance == Decimal("-673740637000000")
    assert reclassified.source_row == 2
