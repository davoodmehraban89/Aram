"""Per-display-line rounding unit (booklet 3 K-2, B1-02; ADR-038/039).

A note's statement presentation is the sum of its display lines, each rounded
half-up to million rial *before* summing. ``rounding_unit="row"`` treats each
ledger row as a display line; ``"total"`` (default) rounds the note total once.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    Company,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    StatementType,
)
from aram_backend.services.statement_build import (
    StatementBuildError,
    build_statements,
)


def _seed(session):
    company = Company(code="R1", name="نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    source = register_source_document(
        session,
        year_id=year.id,
        filename="source.xlsx",
        document_type="general_ledger",
        content=b"rounding-bytes",
    )
    session.flush()
    return year, source


def _row(session, year, source, code, closing, row):
    session.add(
        LedgerBalance(
            year_id=year.id,
            source_document_id=source.id,
            source_sheet="Source",
            source_row=row,
            import_version=1,
            account_full_code=code,
            general_code=code[:2],
            subsidiary_code=code[2:],
            account_name=f"حساب {code}",
            opening=Decimal(0),
            debit=Decimal(max(closing, 0)),
            credit=Decimal(max(-closing, 0)),
            closing=Decimal(closing),
        )
    )


def _note(session, year, number, statement, section, rounding_unit=None):
    cfg = {"statement": statement, "section": section}
    if rounding_unit is not None:
        cfg["rounding_unit"] = rounding_unit
    note = NoteDefinition(
        year_id=year.id, note_number=number, title=f"note {number}", configuration_json=cfg
    )
    session.add(note)
    session.flush()
    return note


def _map(session, year, code, note):
    session.add(
        MappingRule(
            year_id=year.id,
            rule_key=f"{code}->{note.id}",
            account_code=code,
            target_note_id=note.id,
            mapping_type="closing",
        )
    )


def _is_total(session, result, number):
    is_stmt = next(
        s for s in result.statements if s.statement_type == StatementType.INCOME_STATEMENT
    )
    return next(ln for ln in is_stmt.lines if ln.line_label.split(" — ")[0] == number).mapped_total


class TestDisplayLineRounding:
    def test_row_unit_rounds_each_line_then_sums(self, session):
        year, source = _seed(session)
        # Three rows of 1,400,000 rial: each rounds to 1 MR (sum 3); the raw sum
        # 4,200,000 would round to 4 MR. The row unit must give 3, not 4.
        for i, closing in enumerate([1_400_000, 1_400_000, 1_400_000]):
            _row(session, year, source, "641001", closing, 3 + i)
        note = _note(session, year, "6", "IS", "Expenses", rounding_unit="row")
        _map(session, year, "641001", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        # IS Expenses sign -1: each row -1.4 MR -> -1; sum -3 MR, stored whole.
        assert _is_total(session, result, "6") == Decimal(-3_000_000)

    def test_total_unit_rounds_once_at_export(self, session):
        year, source = _seed(session)
        for i, closing in enumerate([1_400_000, 1_400_000, 1_400_000]):
            _row(session, year, source, "641001", closing, 3 + i)
        note = _note(session, year, "6", "IS", "Expenses")  # default total
        _map(session, year, "641001", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        # Exact rial sum preserved; export rounds -4,200,000 -> -4 MR.
        assert _is_total(session, result, "6") == Decimal(-4_200_000)

    def test_row_unit_half_up_boundary(self, session):
        year, source = _seed(session)
        # 500,000 rial = 0.5 MR -> half-up to 1 (away from zero); two rows -> 2 MR.
        _row(session, year, source, "641001", 500_000, 3)
        _row(session, year, source, "641001", 500_000, 4)
        note = _note(session, year, "6", "IS", "Expenses", rounding_unit="row")
        _map(session, year, "641001", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        assert _is_total(session, result, "6") == Decimal(-2_000_000)

    def test_bs_default_total_unchanged(self, session):
        year, source = _seed(session)
        _row(session, year, source, "148348", 1_400_000, 3)
        _row(session, year, source, "148348", 1_400_000, 4)
        note = _note(session, year, "10", "BS", "Assets")  # no rounding_unit
        _map(session, year, "148348", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("BS",))
        session.commit()
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        # Assets sign +1: exact rial sum 2,800,000 preserved (rounded once at export).
        assert bs.lines[0].mapped_total == Decimal(2_800_000)

    def test_invalid_rounding_unit_rejected(self, session):
        year, source = _seed(session)
        _row(session, year, source, "641001", 1_000_000, 3)
        note = _note(session, year, "6", "IS", "Expenses", rounding_unit="bogus")
        _map(session, year, "641001", note)
        session.flush()
        with pytest.raises(StatementBuildError, match="rounding_unit"):
            build_statements(session, year.id, statement_types=("IS",))
