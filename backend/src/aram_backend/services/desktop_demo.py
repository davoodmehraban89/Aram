"""Explicit isolated trial-profile seed; no users, approvals or real sources."""

import csv
import io
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.ingestion import register_source_document
from aram_backend.models import Company, FiscalYear, LedgerBalance, MappingRule, NoteDefinition
from aram_backend.services.source_store import SourceStore


def seed_demo(session: Session, fixture: Path, store: Path) -> None:
    content = fixture.read_bytes()
    data = json.loads(content)
    if session.scalar(select(Company.id).where(Company.code == data["code"])) is not None:
        return
    company = Company(code=data["code"], name=data["name"])
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=data["year"])
    session.add(year)
    session.flush()
    ledger = io.StringIO(newline="")
    writer = csv.writer(ledger)
    writer.writerow(["account", "name", "closing"])
    writer.writerows((item["account"], item["title"], item["closing"]) for item in data["notes"])
    source_content = ledger.getvalue().encode("utf-8-sig")
    source = register_source_document(
        session,
        year_id=year.id,
        filename="synthetic-trial.csv",
        document_type="general_ledger",
        content=source_content,
        store=SourceStore(store),
    )
    session.flush()
    for index, item in enumerate(data["notes"], start=1):
        note = NoteDefinition(
            year_id=year.id,
            note_number=item["number"],
            title=item["title"],
            configuration_json={
                "statement": item["statement"],
                "section": item["section"],
                "rounding_unit": "total",
                "synthetic_trial": True,
            },
        )
        session.add(note)
        session.flush()
        code, closing = item["account"], Decimal(item["closing"])
        session.add(
            MappingRule(
                year_id=year.id,
                rule_key=f"trial-{index}",
                version=1,
                account_code=code,
                target_note_id=note.id,
                mapping_type="closing",
            )
        )
        session.add(
            LedgerBalance(
                year_id=year.id,
                source_document_id=source.id,
                source_sheet="synthetic",
                source_row=index,
                import_version=1,
                account_full_code=code,
                general_code=code[:2],
                subsidiary_code=code[2:],
                account_name=item["title"],
                opening=0,
                debit=max(closing, 0),
                credit=max(-closing, 0),
                closing=closing,
            )
        )
    session.flush()
