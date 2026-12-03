"""Phase 6 reviewable outputs: XLSX + JSON export with exact rial and lineage."""

from __future__ import annotations

import json
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from aram_backend.ledger_parser import parse_ledger
from aram_backend.models import (
    Company,
    FiscalYear,
    MappingRule,
    NoteDefinition,
    NoteRow,
    SourceDocument,
)
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.statement_build import build_statements
from aram_backend.services.statement_export import (
    export_statements_json,
    export_statements_workbook,
)

_HEADER = (
    "حساب,ACCOUNT_NAME,year,نوع,kol,T1_CODE,T2_CODE,T3_CODE,T4_CODE,"
    "OPENING,Debit,Credit,CLOSING,مانده صورت مالی"
)


def _setup(session):
    company = Company(code="X1", name="شرکت نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    # Ordinary closing-based row: acct() reads closing (ADR-020) and the BS
    # Assets sign (+1) keeps it positive, so note value == statement line total.
    content = (_HEADER + "\n1101,نقد و بانک,1404,e,11,,,,,0,0,0,673740637000000,\n").encode("utf-8")
    records = list(parse_ledger(content, "ledger.csv", tolerant=True))
    src = SourceDocument(
        year_id=year.id, filename="ledger.csv", document_type="general_ledger", file_hash="a" * 64
    )
    session.add(src)
    session.flush()
    import_ledger_balances(
        session, year_id=year.id, source_document_id=src.id, records=records, import_version=1
    )
    note = NoteDefinition(
        year_id=year.id,
        note_number="10",
        title="دارایی‌های جاری",
        configuration_json={"statement": "BS", "section": "Assets"},
    )
    session.add(note)
    session.flush()
    session.add(
        MappingRule(
            year_id=year.id,
            rule_key="111101->n",
            account_code="111101",
            target_note_id=note.id,
            mapping_type="closing",
        )
    )
    session.add(NoteRow(note_id=note.id, row_order=0, label="جمع", formula_logic='acct("111101")'))
    session.flush()
    build_statements(session, year.id, statement_types=("BS",))
    return year.id


def test_json_export_exact_rial_and_lineage(session):
    year_id = _setup(session)
    payload = export_statements_json(session, year_id)
    assert payload["year"] == 1404
    bs = next(s for s in payload["statements"] if s["type"] == "BS")
    line = bs["lines"][0]
    assert line["mapped_total_rial"] == "673740637000000"
    assert line["mapped_total_million"] == 673740637
    # Lineage traces to the exact source row.
    assert payload["lineage"], "lineage must not be empty"
    row = payload["lineage"][0]
    assert row["filename"] == "ledger.csv"
    assert row["source_row"] == 2
    assert row["effective_balance_rial"] == "673740637000000"
    # Note evaluated.
    note = payload["notes"][0]
    assert note["rows"][0]["value"] == "673740637000000"


def test_xlsx_export_sheets_and_values(session):
    year_id = _setup(session)
    data = export_statements_workbook(session, year_id)
    wb = load_workbook(BytesIO(data), data_only=True)
    assert "Summary" in wb.sheetnames
    assert "BS" in wb.sheetnames
    assert "Lineage" in wb.sheetnames
    assert "Note 10" in wb.sheetnames
    bs = wb["BS"]
    # header row + one line; rial column is exact integer text.
    assert bs.cell(row=2, column=3).value == "673740637000000"
    assert bs.cell(row=2, column=4).value == 673740637
    lineage = wb["Lineage"]
    assert lineage.max_row >= 2
    wb.close()


def test_json_export_is_serializable(session):
    year_id = _setup(session)
    payload = export_statements_json(session, year_id)
    # Must round-trip through JSON without Decimal leakage.
    text = json.dumps(payload, ensure_ascii=False)
    assert "673740637000000" in text
    assert isinstance(payload["statements"][0]["lines"][0]["mapped_total_rial"], str)
    assert Decimal(payload["statements"][0]["lines"][0]["mapped_total_rial"]) == Decimal(
        "673740637000000"
    )
