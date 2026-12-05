"""Multi-period build wiring + three-column assembly (B1-04; ADR-040/042).

Builds two periods from their own ledgers and assembles the documented
three-column presentation. The restatement is documented manual input; an empty
set leaves prior_restatement == prior_opening. Absent notes yield None, never 0.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from aram_backend.domain.restatement import RestatementSet, parse_restatement_set
from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    AuditEntry,
    Company,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
)
from aram_backend.services.audit import verify_chain
from aram_backend.services.multi_period import (
    MultiPeriodError,
    build_multi_period,
    note_totals_mr,
)


def _seed_year(session, company, year_value, code, closing_mr, note_number):
    year = FiscalYear(company_id=company.id, year=year_value)
    session.add(year)
    session.flush()
    source = register_source_document(
        session,
        year_id=year.id,
        filename=f"source_{year_value}.xlsx",
        document_type="general_ledger",
        content=f"bytes-{year_value}".encode(),
    )
    session.flush()
    closing = Decimal(closing_mr) * Decimal(1_000_000)
    session.add(
        LedgerBalance(
            year_id=year.id,
            source_document_id=source.id,
            source_sheet="Source",
            source_row=3,
            import_version=1,
            account_full_code=code,
            general_code=code[:2],
            subsidiary_code=code[2:],
            account_name=f"حساب {code}",
            opening=Decimal(0),
            debit=Decimal(max(closing, 0)),
            credit=Decimal(max(-closing, 0)),
            closing=closing,
        )
    )
    note = NoteDefinition(
        year_id=year.id,
        note_number=note_number,
        title=f"note {note_number}",
        configuration_json={"statement": "BS", "section": "Assets"},
    )
    session.add(note)
    session.flush()
    session.add(
        MappingRule(
            year_id=year.id,
            rule_key=f"{code}->{note.id}",
            account_code=code,
            target_note_id=note.id,
            mapping_type="closing",
        )
    )
    session.flush()
    return year


def _seed_pair(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    # BS Assets sign +1: closing debit-positive -> positive presentation.
    prior = _seed_year(session, company, 1403, "111001", 429_540_560, "10")
    current = _seed_year(session, company, 1404, "111001", 673_740_637, "10")
    return current, prior


def _rs(delta):
    return parse_restatement_set(
        {
            "year": 1403,
            "entries": [
                {
                    "note": "10",
                    "statement": "BS",
                    "amount_mr": delta,
                    "reason": "restatement of property, plant and equipment on transition",
                    "evidence": "financial_1404.xlsx BS R10C8 vs R10C10",
                }
            ],
        }
    )


class TestNoteTotals:
    def test_empty_when_no_statement(self, session):
        company = Company(code="A1", name="نمونه")
        session.add(company)
        session.flush()
        year = FiscalYear(company_id=company.id, year=1404)
        session.add(year)
        session.flush()
        assert note_totals_mr(session, year.id, "BS") == {}

    def test_reads_built_totals(self, session):
        current, _ = _seed_pair(session)
        from aram_backend.services.statement_build import build_statements

        build_statements(session, current.id, statement_types=("BS",))
        session.flush()
        assert note_totals_mr(session, current.id, "BS") == {"10": 673_740_637}


class TestMultiPeriodBuild:
    def test_empty_restatement_prior_equals_opening(self, session):
        current, prior = _seed_pair(session)
        result = build_multi_period(
            session,
            current.id,
            prior.id,
            restatement=RestatementSet(year=1403),
            statement_types=("BS",),
        )
        session.commit()
        cols = result.columns["BS"]["10"]
        assert cols["current"] == 673_740_637
        assert cols["prior_opening"] == 429_540_560
        assert cols["prior_restatement"] == 429_540_560

    def test_documented_restatement_shifts_prior(self, session):
        current, prior = _seed_pair(session)
        result = build_multi_period(
            session,
            current.id,
            prior.id,
            restatement=_rs(73_397_646),
            statement_types=("BS",),
            actor="tester",
        )
        session.commit()
        cols = result.columns["BS"]["10"]
        assert cols["prior_opening"] == 429_540_560
        assert cols["prior_restatement"] == 502_938_206
        assert cols["current"] == 673_740_637
        entries = session.scalars(
            select(AuditEntry).where(AuditEntry.action == "restatement_applied")
        ).all()
        assert len(entries) == 1
        assert entries[0].actor == "tester"
        assert verify_chain(session)

    def test_absent_note_in_prior_is_none(self, session):
        current, prior = _seed_pair(session)
        # Add a current-only note (no prior counterpart).
        note = NoteDefinition(
            year_id=current.id,
            note_number="11",
            title="note 11",
            configuration_json={"statement": "BS", "section": "Assets"},
        )
        session.add(note)
        session.flush()
        session.add(
            MappingRule(
                year_id=current.id,
                rule_key=f"112001->{note.id}",
                account_code="112001",
                target_note_id=note.id,
                mapping_type="closing",
            )
        )
        source_id = session.scalar(
            select(LedgerBalance.source_document_id).where(LedgerBalance.year_id == current.id)
        )
        session.add(
            LedgerBalance(
                year_id=current.id,
                source_document_id=source_id,
                source_sheet="Source",
                source_row=4,
                import_version=1,
                account_full_code="112001",
                general_code="11",
                subsidiary_code="2001",
                account_name="حساب 112001",
                opening=Decimal(0),
                debit=Decimal(242_194_000_000),
                credit=Decimal(0),
                closing=Decimal(242_194_000_000),
            )
        )
        session.flush()
        result = build_multi_period(
            session,
            current.id,
            prior.id,
            restatement=RestatementSet(year=1403),
            statement_types=("BS",),
        )
        session.commit()
        cols = result.columns["BS"]["11"]
        assert cols["current"] == 242_194
        assert cols["prior_opening"] is None
        assert cols["prior_restatement"] is None

    def test_mismatched_restatement_year_rejected(self, session):
        current, prior = _seed_pair(session)
        bad = parse_restatement_set({"year": 1402, "entries": []})
        with pytest.raises(MultiPeriodError, match="does not match prior period"):
            build_multi_period(
                session, current.id, prior.id, restatement=bad, statement_types=("BS",)
            )

    def test_missing_prior_year_rejected(self, session):
        current, _ = _seed_pair(session)
        with pytest.raises(MultiPeriodError, match="does not exist"):
            build_multi_period(
                session,
                current.id,
                999999,
                restatement=RestatementSet(year=1403),
                statement_types=("BS",),
            )
