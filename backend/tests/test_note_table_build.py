"""Note-table build from the ledger (Q1, booklet 3.1 §3; ADR-046).

Pure-ledger disclosure notes print one line per «یادداشت جزء» (detail-note)
group. These tests prove the engine: grouping by detail-note label, the
statement-balance basis + presentation sign, half-up million-rial rounding, the
Q0-1 residual-allocation policies (largest_remainder / largest_line), derived
subtotal/total rows, mirror columns, prior-year columns, and unmatched-group
reporting. Synthetic data — the real-1404 acceptance is measured by the golden
matrix (notes 13/14/15 current + prior columns, all emitted cells MATCH).
"""

from __future__ import annotations

from decimal import Decimal

from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    Company,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
)
from aram_backend.services.note_table_build import build_note_table


def _year(session, year=1404):
    co = Company(code=f"G{year}", name="golden")
    session.add(co)
    session.flush()
    fy = FiscalYear(company_id=co.id, year=year)
    session.add(fy)
    session.flush()
    src = register_source_document(
        session,
        year_id=fy.id,
        filename="source.xlsx",
        document_type="general_ledger",
        content=f"bytes-{year}".encode(),
    )
    session.flush()
    return fy, src


def _row(session, fy, src, code, detail_note, rial, row, *, sb=True):
    session.add(
        LedgerBalance(
            year_id=fy.id,
            source_document_id=src.id,
            source_sheet="Source",
            source_row=row,
            import_version=1,
            account_full_code=code,
            general_code=code[:2],
            subsidiary_code=code[2:],
            account_name=f"حساب {code}",
            opening=Decimal(0),
            debit=Decimal(0),
            credit=Decimal(0),
            closing=Decimal(rial),
            statement_balance=Decimal(rial) if sb else None,
            source_detail_note=detail_note,
        )
    )


def _note_map(session, fy, number, codes):
    note = NoteDefinition(
        year_id=fy.id,
        note_number=number,
        title=f"note {number}",
        configuration_json={"statement": "BS", "section": "assets"},
    )
    session.add(note)
    session.flush()
    for code in codes:
        session.add(
            MappingRule(
                year_id=fy.id,
                rule_key=f"{code}->{note.id}",
                account_code=code,
                target_note_id=note.id,
                mapping_type="closing",
            )
        )
    session.flush()
    return note


_LAYOUT = {
    "sheet": "22",
    "current_col": 11,
    "prior_col": 13,
    "leaves": [
        {"row": 12, "label": "پیمانکاران جاری"},
        {"row": 13, "label": "خرید مواد اولیه"},
    ],
    "derived": [{"row": 19, "of": [12, 13]}],
}


class TestGrouping:
    def test_groups_by_detail_note_and_rounds_half_up(self, session):
        fy, src = _year(session)
        # Two ledger rows share a detail-note label → one display line.
        _row(session, fy, src, "19001", "پیمانکاران جاری", 4_672_822_900_000, 1)
        _row(session, fy, src, "33001", "پیمانکاران جاری", 100_000, 2)
        _row(session, fy, src, "19002", "خرید مواد اولیه", 282_081_000_000, 3)
        _note_map(session, fy, "13", ["19001", "33001", "19002"])
        res = build_note_table(session, fy.id, "13", _LAYOUT, sign=1)
        assert res.cells[(12, 11)] == 4_672_823
        assert res.cells[(13, 11)] == 282_081
        assert res.cells[(19, 11)] == 4_672_823 + 282_081
        assert res.unmatched_groups == ()

    def test_statement_balance_basis_preferred_over_closing(self, session):
        fy, src = _year(session)
        # closing differs from statement_balance; the latter is authoritative.
        session.add(
            LedgerBalance(
                year_id=fy.id,
                source_document_id=src.id,
                source_sheet="Source",
                source_row=1,
                import_version=1,
                account_full_code="19001",
                account_name="x",
                opening=Decimal(0),
                debit=Decimal(0),
                credit=Decimal(0),
                closing=Decimal(999_000_000),
                statement_balance=Decimal(4_672_823_000_000),
                source_detail_note="پیمانکاران جاری",
            )
        )
        _note_map(session, fy, "13", ["19001"])
        res = build_note_table(session, fy.id, "13", _LAYOUT, sign=1)
        assert res.cells[(12, 11)] == 4_672_823

    def test_sign_applied(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "19001", "پیمانکاران جاری", 5_000_000_000_000, 1)
        _note_map(session, fy, "13", ["19001"])
        res = build_note_table(session, fy.id, "13", _LAYOUT, sign=-1)
        assert res.cells[(12, 11)] == -5_000_000

    def test_unmatched_leaf_reported(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "19001", "پیمانکاران جاری", 1_000_000_000, 1)
        _note_map(session, fy, "13", ["19001"])
        res = build_note_table(session, fy.id, "13", _LAYOUT, sign=1)
        # «خرید مواد اولیه» has no ledger group → reported, value 0.
        assert "خرید مواد اولیه" in res.unmatched_groups
        assert res.cells[(13, 11)] == 0


class TestResidualAllocation:
    def test_largest_remainder_sums_to_rounded_total(self, session):
        fy, src = _year(session)
        # Two lines whose half-up rounds overshoot the rounded total by 1.
        _row(session, fy, src, "19001", "پیمانکاران جاری", 1_400_000, 1)  # 1.4 → 1
        _row(session, fy, src, "19002", "خرید مواد اولیه", 1_400_000, 2)  # 1.4 → 1
        _note_map(session, fy, "13", ["19001", "19002"])
        res = build_note_table(session, fy.id, "13", _LAYOUT, sign=1)
        # total exact = 2.8 → 3; lines must sum to 3 (one bumped to 2).
        assert res.cells[(12, 11)] + res.cells[(13, 11)] == 3
        assert res.cells[(19, 11)] == 3

    def test_largest_line_absorbs_residual(self, session):
        fy, src = _year(session)
        # bank 19934592.757 → 19934593; cash 16543.720 → 16544; total → 19951136.
        _row(session, fy, src, "11001", "بانک", 19_934_592_757_304, 1)
        _row(session, fy, src, "11002", "صندوق", 16_543_720_399, 2)
        _note_map(session, fy, "15", ["11001", "11002"])
        layout = {
            "sheet": "23",
            "current_col": 8,
            "residual": "largest_line",
            "leaves": [{"row": 9, "label": "بانک"}, {"row": 10, "label": "صندوق"}],
            "derived": [{"row": 11, "of": [9, 10]}],
        }
        res = build_note_table(session, fy.id, "15", layout, sign=1)
        assert res.cells[(9, 8)] == 19_934_592  # dominant line absorbs -1
        assert res.cells[(10, 8)] == 16_544
        assert res.cells[(11, 8)] == 19_951_136


class TestDerivedAndMirror:
    def test_mirror_cols(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "18001", "انبار", 9_960_474_000_000, 1)
        _note_map(session, fy, "14", ["18001"])
        layout = {
            "sheet": "22",
            "current_col": 11,
            "mirror_cols": {"7": "current", "9": "zero"},
            "leaves": [{"row": 37, "label": "انبار"}],
            "derived": [{"row": 43, "of": [37]}],
        }
        res = build_note_table(session, fy.id, "14", layout, sign=1)
        assert res.cells[(37, 11)] == 9_960_474
        assert res.cells[(37, 7)] == 9_960_474  # cost mirrors net
        assert res.cells[(37, 9)] == 0  # reduction
        assert res.cells[(43, 11)] == 9_960_474
        assert res.cells[(43, 7)] == 9_960_474


class TestPriorYear:
    def test_prior_column_from_prior_ledger(self, session):
        fy, src = _year(session, 1404)
        pfy, psrc = _year(session, 1403)
        _row(session, fy, src, "19001", "پیمانکاران جاری", 4_672_823_000_000, 1)
        _row(session, pfy, psrc, "19001", "پیمانکاران جاری", 2_829_255_000_000, 1)
        _note_map(session, fy, "13", ["19001"])
        _note_map(session, pfy, "13", ["19001"])
        res = build_note_table(session, fy.id, "13", _LAYOUT, sign=1, prior_year_id=pfy.id)
        assert res.cells[(12, 11)] == 4_672_823
        assert res.cells[(12, 13)] == 2_829_255
        assert res.cells[(19, 13)] == 2_829_255
