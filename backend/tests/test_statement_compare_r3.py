"""R3: official-statement parsing and built-vs-official comparison.

Covers the four different official layouts, the (statement, note) key, the
display-sign policy, the per-row note assignment, and the C-13 feed.
"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from sqlalchemy import select

from aram_backend.domain.controls import check_c13
from aram_backend.models import LedgerBalance, StatementLine
from aram_backend.services.official_parse import (
    parse_equity_matrix,
    parse_note_statement,
    parse_official,
)
from aram_backend.services.statement_build import build_statements
from aram_backend.services.statement_compare import (
    compare_built_statements,
    official_comparisons,
)
from test_statement_build import _map, _note, _setup

D = Decimal


def _official_bytes():
    """A miniature official workbook with the real layouts (BS/IS/EQ/CF)."""
    wb = Workbook()
    bs = wb.active
    bs.title = "وضعيت مالي"
    bs.append(["شرکت نمونه"])
    bs.append(["به تاریخ 29 اسفند 1404"])  # title also contains the year
    bs.append([None, None, "يادداشت", None, None, "سال 1404"])
    bs.append([None, "دارایی", "6", "6", None, 100])
    bs.append([None, "بدهی", "10", "10", None, 60])

    isx = wb.create_sheet("سودوزيان")
    isx.append(["صورت سود و زیان"])
    isx.append([None, None, None, "يادداشت", None, "سال 1404"])
    isx.append([None, "درآمد", "5", "5", None, 250])
    isx.append([None, "هزینه", "7", "7", None, -200])

    eq = wb.create_sheet("حقوق مالكانه")
    eq.append(["صورت تغییرات حقوق مالکانه"])
    eq.append([None, None, "یادداشت", "سرمایه", None, "اندوخته", None, "جمع کل"])
    eq.append(["مانده تجدید ارایه شده در 1404/01/01", None, None, 40, None, 10, None, 50])
    eq.append(["مانده در 1404/12/29", None, None, 40, None, 15, None, 55])

    cf = wb.create_sheet("جريان هاي نقدي")
    cf.append(["صورت جریان‌های نقدی"])
    cf.append([None, None, "يادداشت", None, "سال 1404"])
    cf.append([None, "نقد حاصل از عملیات", "23", None, 30])
    cf.append([None, "تسعیر ارز", "46268", None, 12])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestOfficialParsing:
    def test_year_column_is_not_the_title_row(self, tmp_path):
        path = tmp_path / "official.xlsx"
        path.write_bytes(_official_bytes())
        figures = parse_note_statement(path, "BS", 1404)
        assert {f.key: f.amount for f in figures} == {"6": D(100), "10": D(60)}

    def test_income_statement_notes_and_signs(self, tmp_path):
        path = tmp_path / "official.xlsx"
        path.write_bytes(_official_bytes())
        figures = {f.key: f.amount for f in parse_note_statement(path, "IS", 1404)}
        assert figures == {"5": D(250), "7": D(-200)}

    def test_equity_matrix_yields_opening_changes_closing(self, tmp_path):
        path = tmp_path / "official.xlsx"
        path.write_bytes(_official_bytes())
        figures = {f.key: f.amount for f in parse_equity_matrix(path, 1404)}
        assert figures["سرمایه:opening"] == D(40)
        assert figures["سرمایه:closing"] == D(40)
        assert figures["اندوخته:changes"] == D(5)
        assert figures["جمع کل:closing"] == D(55)

    def test_cf_account_code_is_not_treated_as_a_note(self, tmp_path):
        path = tmp_path / "official.xlsx"
        path.write_bytes(_official_bytes())
        figures = {f.key: f for f in parse_note_statement(path, "CF", 1404)}
        assert figures["23"].kind == "note"
        assert figures["46268"].kind == "account_code"

    def test_all_four_statements_parse_from_bytes(self):
        figures = parse_official(_official_bytes(), 1404)
        assert {f.statement for f in figures} == {"BS", "IS", "EQ", "CF"}

    def test_missing_sheet_yields_nothing(self, tmp_path):
        wb = Workbook()
        wb.active.title = "unrelated"
        path = tmp_path / "empty.xlsx"
        wb.save(path)
        assert parse_note_statement(path, "BS", 1404) == []
        assert parse_equity_matrix(path, 1404) == []


class TestBuiltComparison:
    def _seed(self, session):
        year, source = _setup(session)
        from test_approval_gate import _carry

        _carry(session, year, source, "148348", D(0), D(100_000_000), 3)
        _carry(session, year, source, "241001", D(0), D(-60_000_000), 4)
        n_a = _note(session, year, "6", "نقد", "BS", "Assets")
        n_l = _note(session, year, "10", "پرداختنی", "BS", "Liabilities")
        _map(session, year, "148348", n_a)
        _map(session, year, "241001", n_l)
        session.flush()
        build_statements(session, year.id)
        session.flush()
        return year

    def test_matching_built_lines_report_no_delta(self, session):
        year = self._seed(session)
        report = compare_built_statements(session, year.id, _official_bytes(), 1404)
        bs = {d.note: d for d in report.deltas if d.statement == "BS"}
        assert bs["6"].match and bs["6"].built_million == 100
        assert bs["10"].match and bs["10"].built_million == 60
        assert report.counts()["BS"] == {"matched": 2, "total": 2}

    def test_note_keys_are_scoped_by_statement(self, session):
        year = self._seed(session)
        report = compare_built_statements(session, year.id, _official_bytes(), 1404)
        keys = {(d.statement, d.note) for d in report.deltas}
        assert ("BS", "6") in keys and ("IS", "5") in keys
        # IS 5 has no built line: the gap is reported, never silently dropped.
        is5 = next(d for d in report.deltas if (d.statement, d.note) == ("IS", "5"))
        assert is5.status == "missing_in_build" and not is5.match

    def test_mismatch_carries_account_level_deltas(self, session):
        year = self._seed(session)
        row = session.scalar(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year.id, LedgerBalance.account_full_code == "148348"
            )
        )
        row.closing = D(90_000_000)
        session.flush()
        build_statements(session, year.id)
        session.flush()
        report = compare_built_statements(session, year.id, _official_bytes(), 1404)
        bs6 = next(d for d in report.deltas if (d.statement, d.note) == ("BS", "6"))
        assert not bs6.match and bs6.delta == -10
        assert bs6.accounts and bs6.accounts[0].account_code == "148348"
        assert bs6.accounts[0].million_rounded == 90
        assert bs6.official_cell  # provenance to the exact official cell

    def test_c13_feed_from_the_report(self, session):
        year = self._seed(session)
        report = compare_built_statements(session, year.id, _official_bytes(), 1404)
        feed = official_comparisons(report)
        assert feed and all(c.ours == c.official for c in feed)
        assert check_c13(feed, "ci").passed


class TestStatementBasisAndRowNotes:
    def test_statement_balance_basis_excludes_rows_without_one(self, session):
        year, source = _setup(session)
        from test_approval_gate import _carry

        _carry(session, year, source, "148348", D(0), D(500), 3)
        _carry(session, year, source, "241001", D(0), D(0), 4)
        rows = session.scalars(select(LedgerBalance).where(LedgerBalance.year_id == year.id)).all()
        for r in rows:
            if r.account_full_code == "241001":
                r.statement_balance = D(100)  # only this row feeds the statement
        n = _note(session, year, "6", "نقد", "BS", "Assets")
        _map(session, year, "148348", n)
        _map(session, year, "241001", n)
        session.flush()
        build_statements(session, year.id)
        session.flush()
        line = session.scalar(select(StatementLine).where(StatementLine.target_note_id == n.id))
        # The 500 closing must NOT leak in: the import supplies statement balances.
        assert line.mapped_total == D(100)

    def test_source_note_disambiguates_a_multi_note_account(self, session):
        year, source = _setup(session)
        from test_approval_gate import _carry

        _carry(session, year, source, "148348", D(0), D(100), 3)
        _carry(session, year, source, "148348", D(0), D(40), 4)
        rows = session.scalars(
            select(LedgerBalance).where(LedgerBalance.year_id == year.id)
        ).all()
        rows[0].source_note, rows[1].source_note = "6", "7"
        n6 = _note(session, year, "6", "نقد", "BS", "Assets")
        n7 = _note(session, year, "7", "سایر", "BS", "Assets")
        _map(session, year, "148348", n6)
        _map(session, year, "148348", n7)
        session.flush()
        build_statements(session, year.id)
        session.flush()
        totals = {
            ln.target_note_id: ln.mapped_total
            for ln in session.scalars(select(StatementLine)).all()
        }
        assert totals[n6.id] == D(100) and totals[n7.id] == D(40)

    def test_single_explicit_mapping_overrides_the_source_note(self, session):
        year, source = _setup(session)
        from test_approval_gate import _carry

        _carry(session, year, source, "148348", D(0), D(100), 3)
        row = session.scalar(select(LedgerBalance).where(LedgerBalance.year_id == year.id))
        row.source_note = "6"
        n7 = _note(session, year, "7", "بازطبقه‌بندی", "BS", "Assets")
        _map(session, year, "148348", n7)
        session.flush()
        build_statements(session, year.id)
        session.flush()
        line = session.scalar(select(StatementLine).where(StatementLine.target_note_id == n7.id))
        assert line.mapped_total == D(100)
