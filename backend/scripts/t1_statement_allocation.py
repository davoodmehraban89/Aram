"""Independent fresh-checkout T1 for single-target financial-statement allocation.

This script does not import test fixtures or the target resolver. It creates an
isolated SQLite database, writes synthetic source/mapping evidence, runs the
public statement-build service, and verifies persisted totals and lineage.
"""

from __future__ import annotations

import hashlib
import tempfile
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.database import Base, build_engine, ensure_triggers
from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    Company,
    FiscalYear,
    FinancialStatement,
    LedgerBalance,
    MappingRule,
    MappingSourceEntry,
    MappingSourceVersion,
    NoteDefinition,
    StatementType,
)
from aram_backend.services.statement_build import (
    StatementBuildError,
    build_statements,
    drill_down,
)


def _period(session: Session, code: str):
    company = Company(code=code, name=f"Synthetic T1 {code}")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()

    ledger = register_source_document(
        session,
        year_id=year.id,
        filename="ledger.xlsx",
        document_type="general_ledger",
        content=f"ledger:{code}".encode(),
    )
    mapping_bytes = f"mapping:{code}".encode()
    mapping = register_source_document(
        session,
        year_id=year.id,
        filename="mapping.xlsx",
        document_type="mapping",
        content=mapping_bytes,
    )
    mapping_version = MappingSourceVersion(
        year_id=year.id,
        source_document_id=mapping.id,
        file_hash=hashlib.sha256(mapping_bytes).hexdigest(),
        filename="mapping.xlsx",
        version=1,
        row_count=2,
        column_count=6,
        request_key=f"t1-{code}",
        preview_id=str(uuid4()),
        created_by="independent-t1",
    )
    session.add(mapping_version)
    session.flush()

    entries = []
    for source_row, note_number in ((2, "19-1"), (3, "19-2")):
        entry = MappingSourceEntry(
            year_id=year.id,
            mapping_version_id=mapping_version.id,
            source_row=source_row,
            account_code="241001",
            note_number=note_number,
            note_raw=note_number,
            note_title=f"Note {note_number}",
        )
        session.add(entry)
        entries.append(entry)
    session.flush()
    return year, ledger, entries


def _note(session: Session, year_id: int, number: str) -> NoteDefinition:
    note = NoteDefinition(
        year_id=year_id,
        note_number=number,
        title=f"Payables {number}",
        configuration_json={"statement": "BS", "section": "Liabilities"},
    )
    session.add(note)
    session.flush()
    return note


def _mapping(session: Session, year_id: int, note: NoteDefinition) -> None:
    session.add(
        MappingRule(
            year_id=year_id,
            rule_key=f"241001->{note.id}",
            version=1,
            account_code="241001",
            target_note_id=note.id,
            mapping_type="closing",
        )
    )


def _balance(
    session: Session,
    year_id: int,
    source_id: int,
    entry_id: int,
    source_row: int,
    source_note: str,
    closing: int,
) -> LedgerBalance:
    row = LedgerBalance(
        year_id=year_id,
        source_document_id=source_id,
        mapping_source_entry_id=entry_id,
        mapping_status="matched",
        source_sheet="Source",
        source_row=source_row,
        source_note=source_note,
        import_version=1,
        account_full_code="241001",
        general_code="24",
        subsidiary_code="1001",
        account_name="Trade payables",
        opening=Decimal(0),
        debit=Decimal(max(closing, 0)),
        credit=Decimal(max(-closing, 0)),
        closing=Decimal(closing),
    )
    session.add(row)
    session.flush()
    return row


def _statement_count(session: Session, year_id: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(FinancialStatement)
            .where(FinancialStatement.year_id == year_id)
        )
        or 0
    )


def _check_ambiguous_target(
    session: Session, code: str, source_note: str, closing: int
) -> None:
    year, ledger, entries = _period(session, code)
    first = _note(session, year.id, "19-1")
    second = _note(session, year.id, "19-2")
    _mapping(session, year.id, first)
    _mapping(session, year.id, second)
    _balance(session, year.id, ledger.id, entries[0].id, 3, source_note, closing)

    try:
        build_statements(session, year.id)
    except StatementBuildError as exc:
        assert "241001" in str(exc)
        assert "Source!3" in str(exc)
    else:
        raise AssertionError("ambiguous ledger row was assigned to multiple notes")

    assert _statement_count(session, year.id) == 0
    session.rollback()
    assert _statement_count(session, year.id) == 0


def _check_resolved_allocation(session: Session) -> None:
    year, ledger, entries = _period(session, "T1-RESOLVED")
    first = _note(session, year.id, "19-1")
    second = _note(session, year.id, "19-2")
    _mapping(session, year.id, first)
    _mapping(session, year.id, second)
    session.add(
        MappingRule(
            year_id=year.id,
            rule_key=f"241001->{first.id}",
            version=2,
            account_code="241001",
            target_note_id=first.id,
            mapping_type="closing",
        )
    )
    first_balance = _balance(
        session, year.id, ledger.id, entries[0].id, 3, "19-1", -700
    )
    second_balance = _balance(
        session, year.id, ledger.id, entries[1].id, 4, "19-2", -300
    )

    result = build_statements(session, year.id)
    session.flush()
    balance_sheet = next(
        item
        for item in result.statements
        if item.statement_type == StatementType.BALANCE_SHEET
    )
    lines = {line.target_note_id: line for line in balance_sheet.lines}
    assert lines[first.id].mapped_total == Decimal(700)
    assert lines[second.id].mapped_total == Decimal(300)
    assert sum(line.mapped_total for line in lines.values()) == Decimal(1000)

    first_rows = drill_down(session, lines[first.id].id)["accounts"]
    second_rows = drill_down(session, lines[second.id].id)["accounts"]
    assert [row["ledger_balance_id"] for row in first_rows] == [first_balance.id]
    assert [row["ledger_balance_id"] for row in second_rows] == [second_balance.id]
    assert [row["source"]["row"] for row in first_rows] == [3]
    assert [row["source"]["row"] for row in second_rows] == [4]
    assert [row["source_note"] for row in first_rows] == ["19-1"]
    assert [row["source_note"] for row in second_rows] == ["19-2"]
    assert [row["mapping_source_entry_id"] for row in first_rows] == [entries[0].id]
    assert [row["mapping_source_entry_id"] for row in second_rows] == [entries[1].id]
    assert len(first_rows) == len(second_rows) == 1
    assert first_balance.closing + second_balance.closing == Decimal(-1000)


def _check_cross_year_target(session: Session) -> None:
    first_year, first_ledger, first_entries = _period(session, "T1-CROSS-A")
    second_year, _, _ = _period(session, "T1-CROSS-B")
    foreign_note = _note(session, second_year.id, "19-1")
    _balance(
        session, first_year.id, first_ledger.id, first_entries[0].id, 3, "19-1", -100
    )
    session.add(
        MappingRule(
            year_id=first_year.id,
            rule_key="cross-year-target",
            version=1,
            account_code="241001",
            target_note_id=foreign_note.id,
            mapping_type="closing",
        )
    )

    try:
        session.flush()
    except ValueError as exc:
        assert "same fiscal year" in str(exc)
    else:
        raise AssertionError("cross-year note target was persisted")

    session.rollback()
    assert _statement_count(session, first_year.id) == 0


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="aram-statement-t1-") as directory:
        database = Path(directory) / "t1.sqlite"
        engine = build_engine(f"sqlite:///{database}")
        try:
            Base.metadata.create_all(engine)
            ensure_triggers(engine)
            with Session(engine, expire_on_commit=False) as session:
                cases = (
                    ("", 100),
                    ("", -100),
                    ("999", 100),
                    ("999", -100),
                )
                for index, (source_note, closing) in enumerate(cases, start=1):
                    _check_ambiguous_target(
                        session,
                        f"T1-AMB-{index}-{uuid4().hex[:6]}",
                        source_note,
                        closing,
                    )
                _check_resolved_allocation(session)
                _check_cross_year_target(session)
            print(
                "PASS: independent statement T1; ambiguous positive/negative and "
                "unmatched rows fail closed; 700/300 allocation conserves 1,000 rial; "
                "duplicate rules do not multiply; row/note/mapping lineage is disjoint; "
                "cross-year targets are rejected"
            )
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
