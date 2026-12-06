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

from sqlalchemy import select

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


class TestPerLineRounding:
    """``residual: per_line`` — the official column filled one cell at a time.

    Note 18-1 (sheet 24) proves the workbook was filled per cell: it prints
    58,654,446.996 as 58,654,447 and 1,027,747.255 as 1,027,747, which no
    residual-preserving policy can reproduce. Its subtotals are not the sum of
    the printed leaves either — they are the half-up round of the subtotal's own
    exact figure.
    """

    def test_leaves_keep_their_own_half_up_round(self, session):
        fy, src = _year(session)
        # .996 rounds up, .255 rounds down: a largest_remainder policy would move
        # one of these to make the pair sum to the rounded total (2,000,000).
        _row(session, fy, src, "21001", "الف", 58_654_446_996_000, 1)
        _row(session, fy, src, "21002", "ب", 1_027_747_255_000, 2)
        _note_map(session, fy, "18-1", ["21001", "21002"])
        layout = {
            "sheet": "24",
            "current_col": 9,
            "sign": 1,
            "residual": "per_line",
            "leaves": [
                {"row": 10, "label": "الف"},
                {"row": 21, "label": "ب"},
            ],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=1)
        assert res.cells[(10, 9)] == 58_654_447
        assert res.cells[(21, 9)] == 1_027_747

    def test_subtotal_rounds_its_own_exact_sum_not_the_printed_leaves(self, session):
        fy, src = _year(session)
        # Leaves print 90,386,404 + 3,236,728 + 4,799,247 = 98,422,379, but the
        # subtotal's own exact sum is 98,422,378.231 → prints 98,422,378.
        _row(session, fy, src, "21001", "الف", 90_386_404_006_000, 1)
        _row(session, fy, src, "21002", "ب", 3_236_727_694_000, 2)
        _row(session, fy, src, "21003", "ج", 4_799_246_531_000, 3)
        _note_map(session, fy, "18-1", ["21001", "21002", "21003"])
        layout = {
            "sheet": "24",
            "current_col": 9,
            "residual": "per_line",
            "leaves": [
                {"row": 10, "label": "الف"},
                {"row": 11, "label": "ب"},
                {"row": 12, "label": "ج"},
            ],
            "derived": [{"row": 14, "of": [10, 11, 12]}],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=1)
        assert res.cells[(10, 9)] == 90_386_404
        assert res.cells[(14, 9)] == 98_422_378
        # The printed leaves genuinely do not add up to the printed subtotal.
        assert res.cells[(10, 9)] + res.cells[(11, 9)] + res.cells[(12, 9)] == 98_422_379

    def test_default_policy_still_allocates_the_residual(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "21001", "الف", 58_654_446_996_000, 1)
        _row(session, fy, src, "21002", "ب", 1_027_747_255_000, 2)
        _note_map(session, fy, "18-1", ["21001", "21002"])
        layout = {
            "sheet": "24",
            "current_col": 9,
            "leaves": [{"row": 10, "label": "الف"}, {"row": 21, "label": "ب"}],
            "derived": [{"row": 23, "of": [10, 21]}],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=1)
        target = res.cells[(23, 9)]
        assert res.cells[(10, 9)] + res.cells[(21, 9)] == target


class TestWhitespaceInsensitiveLabels:
    def test_double_space_in_the_ledger_label_still_resolves(self, session):
        fy, src = _year(session)
        # Ledger pads with a double space; the official row prints a single one.
        _row(session, fy, src, "21001", "اشخاص وابسته-  شركت ملي", 90_386_403_000_000, 1)
        _note_map(session, fy, "18-1", ["21001"])
        layout = {
            "sheet": "24",
            "current_col": 9,
            "leaves": [{"row": 10, "label": "اشخاص وابسته- شركت ملي"}],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=1)
        assert res.cells[(10, 9)] == 90_386_403
        assert res.unmatched_groups == ()

    def test_short_label_prefers_the_exact_group_over_a_longer_prefix(self, session):
        fy, src = _year(session)
        # «سایر» must resolve to «سایر», not to «سایر مشتریان» (both exist).
        _row(session, fy, src, "21001", "سایر مشتریان", 1_282_770_000_000, 1)
        _row(session, fy, src, "21002", "سایر", 258_203_000_000, 2)
        _note_map(session, fy, "18-1", ["21001", "21002"])
        layout = {
            "sheet": "20",
            "current_col": 8,
            "residual": "per_line",
            "leaves": [
                {"row": 12, "label": "سایر مشتریان"},
                {"row": 21, "label": "سایر"},
            ],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=1)
        assert res.cells[(12, 8)] == 1_282_770
        assert res.cells[(21, 8)] == 258_203


class TestSourceNoteIsolation:
    def test_rows_of_another_note_do_not_leak_into_the_group(self, session):
        """One account feeds two notes; each note keeps its own rows.

        Five receivable accounts carry both long-term loans (12-2) and a
        short-term employee balance (12-1). Grouping on the label alone folded
        12-2's «سایر» (119,187) into 12-1's «سایر» (258,203) → 377,390.
        """
        fy, src = _year(session)
        _row(session, fy, src, "21001", "سایر", 258_203_000_000, 1)
        _row(session, fy, src, "21001", "سایر", 119_187_000_000, 2)
        # Tag the second row with its own source note.
        from aram_backend.models import LedgerBalance

        second = session.scalars(select(LedgerBalance).where(LedgerBalance.source_row == 2)).one()
        second.source_note = "12-2"
        first = session.scalars(select(LedgerBalance).where(LedgerBalance.source_row == 1)).one()
        first.source_note = "12-1"
        session.flush()
        _note_map(session, fy, "12-1", ["21001"])
        _note_map(session, fy, "12-2", ["21001"])
        layout = {
            "sheet": "20",
            "current_col": 8,
            "residual": "per_line",
            "leaves": [{"row": 21, "label": "سایر"}],
        }
        res = build_note_table(session, fy.id, "12-1", layout, sign=1)
        assert res.cells[(21, 8)] == 258_203

    def test_untagged_rows_are_kept(self, session):
        """A blank source note must not silently drop the row."""
        fy, src = _year(session)
        _row(session, fy, src, "21001", "سایر", 258_203_000_000, 1)
        _note_map(session, fy, "12-1", ["21001"])
        layout = {
            "sheet": "20",
            "current_col": 8,
            "residual": "per_line",
            "leaves": [{"row": 21, "label": "سایر"}],
        }
        res = build_note_table(session, fy.id, "12-1", layout, sign=1)
        assert res.cells[(21, 8)] == 258_203


class TestGroupByCodeLevel:
    """``group_by`` lets a note group by an account level instead of a label.

    A per-counterparty note prints one row per *customer account*, which the
    ledger carries as a T2 code (column 14), not as a «یادداشت جزء» label — every
    such row shares one label, so label grouping would collapse them all.
    """

    def _row_t2(self, session, fy, src, code, t2, detail, rial, row):
        from aram_backend.models import LedgerBalance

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
                detail2_code=t2,
                account_name=f"حساب {code}",
                opening=Decimal(0),
                debit=Decimal(0),
                credit=Decimal(0),
                closing=Decimal(rial),
                statement_balance=Decimal(rial),
                source_detail_note=detail,
                source_note="18-1",
            )
        )

    def test_groups_one_row_per_account_code(self, session):
        fy, src = _year(session)
        # Both rows share the same detail-note label; only detail2 separates them.
        self._row_t2(
            session, fy, src, "158360", "22300000158424", "سایر مشتریان", -4_455_797_000_000, 1
        )
        self._row_t2(
            session, fy, src, "158360", "22300000158403", "سایر مشتریان", -125_249_000_000, 2
        )
        _note_map(session, fy, "18-1", ["158360"])
        layout = {
            "sheet": "26",
            "current_col": 7,
            "sign": -1,
            "residual": "per_line",
            "group_by": "detail2",
            "leaves": [
                {"row": 7, "code": "22300000158424"},
                {"row": 8, "code": "22300000158403"},
            ],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=-1)
        assert res.cells[(7, 7)] == 4_455_797
        assert res.cells[(8, 7)] == 125_249
        assert res.unmatched_groups == ()

    def test_unknown_code_is_reported_not_guessed(self, session):
        fy, src = _year(session)
        self._row_t2(
            session, fy, src, "158360", "22300000158424", "سایر مشتریان", -4_455_797_000_000, 1
        )
        _note_map(session, fy, "18-1", ["158360"])
        layout = {
            "sheet": "26",
            "current_col": 7,
            "sign": -1,
            "residual": "per_line",
            "group_by": "detail2",
            "leaves": [{"row": 7, "code": "22300000159999"}],
        }
        res = build_note_table(session, fy.id, "18-1", layout, sign=-1)
        assert res.cells[(7, 7)] == 0
        assert "22300000159999" in res.unmatched_groups

    def test_bad_group_by_is_refused(self, session):
        import pytest

        from aram_backend.services.note_table_build import NoteTableBuildError

        fy, src = _year(session)
        _row(session, fy, src, "21001", "الف", 1_000_000_000, 1)
        _note_map(session, fy, "18-1", ["21001"])
        layout = {
            "sheet": "26",
            "current_col": 7,
            "group_by": "account_name",
            "leaves": [{"row": 7, "label": "الف"}],
        }
        with pytest.raises(NoteTableBuildError, match="group_by must be one of"):
            build_note_table(session, fy.id, "18-1", layout)


class TestColsFanOut:
    """A leaf may fan one value into several printed columns (note 6)."""

    def test_cols_roles_write_named_columns_and_leave_prior_empty(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "2140011", "هزینه", 5_000_000_000_000, 1)
        _note_map(session, fy, "6", ["2140011"])
        layout = {
            "sheet": "12",
            "current_col": 11,
            "prior_col": 13,
            "leaves": [
                {
                    "row": 10,
                    "label": "هزینه",
                    "cols": {"5": "zero", "7": "current", "9": "current", "11": "current"},
                }
            ],
        }
        res = build_note_table(session, fy.id, "6", layout, sign=1)
        assert res.cells[(10, 5)] == 0
        assert res.cells[(10, 7)] == 5_000_000
        assert res.cells[(10, 9)] == 5_000_000
        assert res.cells[(10, 11)] == 5_000_000
        # prior_col is not named by the leaf: no column is invented for it.
        assert (10, 13) not in res.cells

    def test_derived_row_fills_every_leaf_column(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "2140011", "الف", 5_000_000_000_000, 1)
        _row(session, fy, src, "2140016", "ب", 3_000_000_000_000, 2)
        _note_map(session, fy, "6", ["2140011", "2140016"])
        layout = {
            "sheet": "12",
            "current_col": 11,
            "prior_col": -1,
            "leaves": [
                {"row": 10, "label": "الف", "cols": {"9": "current", "11": "current"}},
                {"row": 11, "label": "ب", "cols": {"9": "current", "11": "current"}},
            ],
            "derived": [{"row": 12, "of": [10, 11]}],
        }
        res = build_note_table(session, fy.id, "6", layout, sign=1)
        assert res.cells[(12, 9)] == res.cells[(10, 9)] + res.cells[(11, 9)]
        assert res.cells[(12, 11)] == res.cells[(10, 11)] + res.cells[(11, 11)]


class TestSignDrivenAndMultiNoteColumns:
    """Note 27-3: a signed party balance picks its column, from several notes."""

    def test_positive_and_negative_roles_split_one_balance(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "19001", "پیمانکاران جاری", 5_000_000_000_000, 1)
        _note_map(session, fy, "13", ["19001"])
        layout = {
            "sheet": "34",
            "current_col": 11,
            "prior_col": -1,
            "leaves": [
                {
                    "row": 10,
                    "label": "پیمانکاران جاری",
                    "cols": {"4": "positive", "5": "negative"},
                }
            ],
        }
        res = build_note_table(session, fy.id, "13", layout, sign=1)
        assert res.cells[(10, 4)] == 5_000_000  # positive -> receivable column
        assert res.cells[(10, 5)] == 0

    def test_negative_balance_lands_in_the_payable_column(self, session):
        fy, src = _year(session)
        _row(session, fy, src, "19001", "پیمانکاران جاری", -5_000_000_000_000, 1)
        _note_map(session, fy, "13", ["19001"])
        layout = {
            "sheet": "34",
            "current_col": 11,
            "prior_col": -1,
            "leaves": [
                {
                    "row": 10,
                    "label": "پیمانکاران جاری",
                    "cols": {"4": "positive", "5": "negative"},
                }
            ],
        }
        res = build_note_table(session, fy.id, "13", layout, sign=1)
        assert res.cells[(10, 4)] == 0
        assert res.cells[(10, 5)] == -5_000_000

    def test_source_notes_draws_from_several_ledger_notes(self, session):
        fy, src = _year(session)
        # The same party code carries a receivable on note 12-1 and nothing on
        # 19-1; the printed note must still find it.
        session.add(
            LedgerBalance(
                year_id=fy.id,
                source_document_id=src.id,
                source_sheet="Source",
                source_row=1,
                import_version=1,
                account_full_code="19001",
                account_name="حساب 19001",
                opening=Decimal(0),
                debit=Decimal(0),
                credit=Decimal(0),
                closing=Decimal(7_000_000_000_000),
                statement_balance=Decimal(7_000_000_000_000),
                source_note="12-1",
                source_detail_note="پیمانکاران جاری",
            )
        )
        layout = {
            "sheet": "34",
            "current_col": 4,
            "prior_col": -1,
            "group_by": "label",
            "source_notes": ["12-1", "19-1"],
            "leaves": [{"row": 10, "label": "پیمانکاران جاری"}],
        }
        res = build_note_table(session, fy.id, "27-3", layout, sign=1)
        assert res.cells[(10, 4)] == 7_000_000
