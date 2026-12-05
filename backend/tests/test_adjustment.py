"""Statement adjustment layer (booklet 3 B1-03, K-3; ADR-038/039).

Documented, audited adjustments to a note's presentation total: reclass between
notes, derived note values, and type-o rewrites. Never estimates; evidence is
mandatory and each application is recorded in the hash-chained audit log.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from aram_backend.domain.adjustment import (
    Adjustment,
    AdjustmentError,
    parse_adjustment,
    parse_adjustments,
)
from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    AuditEntry,
    Company,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    StatementType,
)
from aram_backend.services.audit import verify_chain
from aram_backend.services.statement_build import StatementBuildError, build_statements


def _valid_raw() -> dict:
    return {
        "note": "8",
        "statement": "IS",
        "amount_mr": 1111554,
        "kind": "reclass",
        "reason": "official IS column-11 reclass between other income and other expenses",
        "evidence": "financial_1404.xlsx IS R14C11",
    }


class TestAdjustmentValidation:
    def test_valid(self):
        adj = parse_adjustment(_valid_raw())
        assert adj.amount_mr == 1111554
        assert adj.kind == "reclass"

    def test_all_kinds_accepted(self):
        for kind in ("reclass", "derived", "rewrite"):
            raw = _valid_raw()
            raw["kind"] = kind
            assert parse_adjustment(raw).kind == kind

    def test_bad_kind_rejected(self):
        raw = _valid_raw()
        raw["kind"] = "plug"
        with pytest.raises(AdjustmentError, match="kind"):
            parse_adjustment(raw)

    def test_bad_statement_rejected(self):
        raw = _valid_raw()
        raw["statement"] = "XX"
        with pytest.raises(AdjustmentError, match="statement"):
            parse_adjustment(raw)

    def test_non_integer_amount_rejected(self):
        raw = _valid_raw()
        raw["amount_mr"] = 1.5
        with pytest.raises(AdjustmentError, match="amount_mr"):
            parse_adjustment(raw)

    def test_bool_amount_rejected(self):
        raw = _valid_raw()
        raw["amount_mr"] = True
        with pytest.raises(AdjustmentError, match="amount_mr"):
            parse_adjustment(raw)

    def test_missing_reason_rejected(self):
        raw = _valid_raw()
        raw["reason"] = ""
        with pytest.raises(AdjustmentError, match="reason"):
            parse_adjustment(raw)

    def test_missing_evidence_rejected(self):
        raw = _valid_raw()
        raw["evidence"] = ""
        with pytest.raises(AdjustmentError, match="evidence"):
            parse_adjustment(raw)

    def test_parse_adjustments_list(self):
        adjs = parse_adjustments([_valid_raw(), _valid_raw()])
        assert len(adjs) == 2
        assert all(isinstance(a, Adjustment) for a in adjs)

    def test_parse_adjustments_non_list_rejected(self):
        with pytest.raises(AdjustmentError, match="list"):
            parse_adjustments({})


def _seed(session):
    company = Company(code="A1", name="نمونه")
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
        content=b"adjustment-bytes",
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


def _note(session, year, number, statement, section):
    note = NoteDefinition(
        year_id=year.id,
        note_number=number,
        title=f"note {number}",
        configuration_json={"statement": statement, "section": section},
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


def _line_total(result, number):
    is_stmt = next(
        s for s in result.statements if s.statement_type == StatementType.INCOME_STATEMENT
    )
    return next(ln for ln in is_stmt.lines if ln.line_label.split(" — ")[0] == number).mapped_total


class TestAdjustmentBuild:
    def test_reclass_shifts_total_and_audits(self, session):
        year, source = _seed(session)
        # IS Expenses sign -1 x closing -431,960 MR -> +431,960 MR base.
        _row(session, year, source, "698521", -431_960_000_000, 3)
        note = _note(session, year, "8", "IS", "Expenses")
        _map(session, year, "698521", note)
        session.flush()
        adj = parse_adjustment(_valid_raw())  # +1,111,554 MR
        result = build_statements(
            session, year.id, statement_types=("IS",), adjustments=(adj,), actor="tester"
        )
        session.commit()
        assert _line_total(result, "8") == Decimal(1_543_514_000_000)
        entries = session.scalars(
            select(AuditEntry).where(AuditEntry.action == "statement_adjustment")
        ).all()
        assert len(entries) == 1
        assert entries[0].actor == "tester"
        assert verify_chain(session)

    def test_derived_note_value_from_zero_base(self, session):
        year, _ = _seed(session)
        # Derived tax note: no ledger mapping, base zero.
        _note(session, year, "20-3", "IS", "Expenses")
        session.flush()
        adj = Adjustment(
            note_number="20-3",
            statement="IS",
            amount_mr=-4697329,
            kind="derived",
            reason="closing 8,833,412 - opening 4,285,509 + paid 149,426",
            evidence="ledger note21 1404/1403 + official note20 paid",
        )
        result = build_statements(
            session, year.id, statement_types=("IS",), adjustments=(adj,)
        )
        session.commit()
        assert _line_total(result, "20-3") == Decimal(-4_697_329_000_000)

    def test_missing_target_raises(self, session):
        year, _ = _seed(session)
        _note(session, year, "8", "IS", "Expenses")
        session.flush()
        adj = Adjustment("99", "IS", 1, "reclass", "r", "e")
        with pytest.raises(StatementBuildError, match="does not exist"):
            build_statements(session, year.id, statement_types=("IS",), adjustments=(adj,))

    def test_bs_unaffected_by_is_adjustment(self, session):
        year, source = _seed(session)
        _row(session, year, source, "148348", 100_000_000, 3)
        bs_note = _note(session, year, "10", "BS", "Assets")
        _map(session, year, "148348", bs_note)
        _note(session, year, "8", "IS", "Expenses")
        session.flush()
        adj = parse_adjustment(_valid_raw())
        result = build_statements(
            session, year.id, statement_types=("BS", "IS"), adjustments=(adj,)
        )
        session.commit()
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        assert bs.lines[0].mapped_total == Decimal(100_000_000)

    def test_no_adjustments_no_audit(self, session):
        year, source = _seed(session)
        _row(session, year, source, "698521", -431_960_000_000, 3)
        note = _note(session, year, "8", "IS", "Expenses")
        _map(session, year, "698521", note)
        session.flush()
        build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        entries = session.scalars(
            select(AuditEntry).where(AuditEntry.action == "statement_adjustment")
        ).all()
        assert entries == []
