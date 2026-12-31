"""Phase 1 acceptance: persistent statement build + drill-down + vertical-slice API."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from aram_backend.domain.normalization import decimal_from_cell, normalize_code
from aram_backend.ingestion import register_source_document
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.models import (
    Company,
    FinancialStatement,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    StatementType,
)
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.statement_build import (
    StatementBuildError,
    build_statements,
    drill_down,
)


def _setup(session):
    company = Company(code="V1", name="شرکت نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    source = register_source_document(
        session,
        year_id=year.id,
        filename="source_1404.xlsx",
        document_type="general_ledger",
        content=b"vertical-slice-bytes",
    )
    session.flush()
    return year, source


def _balance(session, year, source, code, closing, row, *, source_note=None):
    session.add(
        LedgerBalance(
            year_id=year.id,
            source_document_id=source.id,
            source_sheet="Source",
            source_row=row,
            source_note=source_note,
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


def _note(session, year, number, title, statement, section):
    note = NoteDefinition(
        year_id=year.id,
        note_number=number,
        title=title,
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


def _seed_full(session):
    year, source = _setup(session)
    _balance(session, year, source, "148348", 100, 3)  # asset
    _balance(session, year, source, "241001", -60, 4)  # liability
    _balance(session, year, source, "341001", -40, 5)  # equity
    _balance(session, year, source, "541001", -250, 6)  # revenue
    _balance(session, year, source, "641001", 200, 7)  # expense
    n_cash = _note(session, year, "6", "نقد", "BS", "Assets")
    n_pay = _note(session, year, "10", "پرداختنی", "BS", "Liabilities")
    n_cap = _note(session, year, "12", "سرمایه", "BS", "Equity")
    n_rev = _note(session, year, "20", "فروش", "IS", "Revenue")
    n_exp = _note(session, year, "22", "بهای تمام‌شده", "IS", "Expenses")
    _map(session, year, "148348", n_cash)
    _map(session, year, "241001", n_pay)
    _map(session, year, "341001", n_cap)
    _map(session, year, "541001", n_rev)
    _map(session, year, "641001", n_exp)
    session.flush()
    return year, n_cash


class TestStatementBuild:
    def test_bs_is_totals_and_signs(self, session):
        year, _ = _seed_full(session)
        result = build_statements(session, year.id)
        session.commit()
        assert {s.statement_type for s in result.statements} == {
            StatementType.BALANCE_SHEET,
            StatementType.INCOME_STATEMENT,
        }
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        totals = {ln.line_label.split(" — ")[0]: ln.mapped_total for ln in bs.lines}
        assert totals["6"] == Decimal(100)  # asset +1
        assert totals["10"] == Decimal(60)  # liability -1 x -60
        assert totals["12"] == Decimal(40)  # equity -1 x -40
        is_stmt = next(
            s for s in result.statements if s.statement_type == StatementType.INCOME_STATEMENT
        )
        is_totals = {ln.line_label.split(" — ")[0]: ln.mapped_total for ln in is_stmt.lines}
        assert is_totals["20"] == Decimal(250)  # revenue -1 x -250
        # ADR-032: the official IS presents expenses negative, so -1 x 200.
        assert is_totals["22"] == Decimal(-200)

    def test_drilldown_to_source_row(self, session):
        year, n_cash = _seed_full(session)
        result = build_statements(session, year.id)
        session.commit()
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        cash_line = next(ln for ln in bs.lines if ln.target_note_id == n_cash.id)
        lineage = drill_down(session, cash_line.id)
        assert lineage["note"]["note_number"] == "6"
        assert len(lineage["accounts"]) == 1
        acct = lineage["accounts"][0]
        assert acct["account_full_code"] == "148348"
        assert acct["source"]["filename"] == "source_1404.xlsx"
        assert acct["source"]["sheet"] == "Source"
        assert acct["source"]["row"] == 3
        assert acct["source"]["file_hash"]

    def test_new_version_per_build(self, session):
        year, _ = _seed_full(session)
        r1 = build_statements(session, year.id)
        session.commit()
        r2 = build_statements(session, year.id)
        session.commit()
        v1 = {s.statement_type: s.version for s in r1.statements}
        v2 = {s.statement_type: s.version for s in r2.statements}
        assert v2[StatementType.BALANCE_SHEET] == v1[StatementType.BALANCE_SHEET] + 1

    def test_unmapped_active_account_surfaced(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        session.flush()
        result = build_statements(session, year.id)
        session.commit()
        assert "148348" in result.unmapped_accounts

    def test_unknown_statement_type_raises(self, session):
        year, _ = _seed_full(session)
        with pytest.raises(StatementBuildError):
            build_statements(session, year.id, statement_types=("XX",))


# --------------------------------------------------------------- API e2e
CSV = (
    "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
    "8348,14,نقد,1404,O,,,,,0,100,0,100\n"
    "1001,24,پرداختنی,1404,O,,,,,0,0,60,-60\n"
).encode()


class TestVerticalSliceApi:
    def test_end_to_end(self, api_client):
        c = api_client
        r = c.post("/api/v1/companies", json={"code": "E2E", "name": "شرکت", "year": 1404})
        assert r.status_code == 200
        year_id = r.json()["year_id"]

        r = c.post(
            f"/api/v1/years/{year_id}/ledger",
            files={"file": ("ledger.csv", CSV, "text/csv")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["accounts_imported"] == 2

        r = c.post(
            f"/api/v1/years/{year_id}/notes",
            json={"note_number": "6", "title": "نقد", "statement": "BS", "section": "Assets"},
        )
        note_id = r.json()["note_id"]
        r = c.post(
            f"/api/v1/years/{year_id}/mappings",
            json={"account_code": "148348", "target_note_id": note_id},
        )
        assert r.status_code == 200

        r = c.post(f"/api/v1/years/{year_id}/statements/build")
        assert r.status_code == 200, r.text
        assert "148348" not in r.json()["unmapped_accounts"]

        r = c.get(f"/api/v1/years/{year_id}/statements")
        assert r.status_code == 200
        bs = next(s for s in r.json()["statements"] if s["type"] == "BS")
        cash_line = next(ln for ln in bs["lines"] if ln["target_note_id"] == note_id)
        assert cash_line["mapped_total"] == "100"

        r = c.get(f"/api/v1/statement-lines/{cash_line['id']}/drilldown")
        assert r.status_code == 200
        acct = r.json()["accounts"][0]
        assert acct["source"]["filename"] == "ledger.csv"
        assert acct["source"]["row"] == 2

    def test_preflight_reports_controls(self, api_client):
        c = api_client
        year_id = c.post(
            "/api/v1/companies", json={"code": "PF", "name": "x", "year": 1404}
        ).json()["year_id"]
        c.post(f"/api/v1/years/{year_id}/ledger", files={"file": ("l.csv", CSV, "text/csv")})
        r = c.get(f"/api/v1/years/{year_id}/preflight")
        assert r.status_code == 200
        codes = {ctl["code"] for ctl in r.json()["controls"]}
        assert codes == {f"C-{i:02d}" for i in range(1, 16)}


# ------------------------------------------------- bounded real-data smoke
_REPO_ROOT = Path(__file__).resolve().parents[2]
_LEDGER_1404 = _REPO_ROOT / "data" / "source_ledgers" / "source_1404.xlsx"


@pytest.mark.skipif(not _LEDGER_1404.exists(), reason="canonical ledger not present")
class TestRealDataVerticalSlice:
    """Bounded read-only smoke: real 1404 rows -> import -> build -> drill-down.

    Proves the persistent pipeline and lineage on canonical account codes/rows.
    Full rial-for-rial reconciliation against official statements is Phase 4.
    """

    def _records(self, limit=3000):
        wb = load_workbook(_LEDGER_1404, read_only=True, data_only=True, keep_links=False)
        ws = wb["Source"]
        rows = ws.iter_rows(values_only=True)
        next(rows)
        header = next(rows)
        idx = {str(v).strip(): i for i, v in enumerate(header) if v is not None}
        out = []
        for row_number, vals in enumerate(rows, start=3):
            if not any(v is not None for v in vals):
                continue
            try:
                year = int(decimal_from_cell(vals[idx["year"]], row=row_number, field="year"))
                if year != 1404:
                    continue
                money = [vals[idx[k]] for k in ("OPENING", "Debit", "Credit", "CLOSING")]
                if any(m is None for m in money):
                    continue
                rec = LedgerRecord(
                    row_number=row_number,
                    account_code=normalize_code(vals[idx["حساب"]], row=row_number, field="حساب"),
                    general_code=normalize_code(vals[idx["kol"]], row=row_number, field="kol"),
                    account_name=str(vals[idx["ACCOUNT_NAME"]] or ""),
                    source_year=year,
                    entry_type=str(vals[idx["نوع"]] or ""),
                    t1_code=None,
                    t2_code=None,
                    t3_code=None,
                    t4_code=None,
                    opening=decimal_from_cell(money[0], row=row_number, field="OPENING"),
                    debit=decimal_from_cell(money[1], row=row_number, field="Debit"),
                    credit=decimal_from_cell(money[2], row=row_number, field="Credit"),
                    closing=decimal_from_cell(money[3], row=row_number, field="CLOSING"),
                )
            except Exception:
                continue
            out.append(rec)
            if len(out) >= limit:
                break
        wb.close()
        return out

    def test_import_build_drilldown_on_real_rows(self, session):
        records = self._records()
        assert len(records) > 100
        year, source = _setup(session)
        count = import_ledger_balances(
            session, year_id=year.id, source_document_id=source.id, records=records
        )
        assert count > 0
        first = records[0]
        code = (first.general_code or "") + first.account_code
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _map(session, year, code, note)
        session.flush()
        result = build_statements(session, year.id)
        session.commit()
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        line = next(ln for ln in bs.lines if ln.target_note_id == note.id)
        lineage = drill_down(session, line.id)
        assert lineage["accounts"], "drill-down must reach real ledger rows"
        src = lineage["accounts"][0]["source"]
        assert src["filename"] == "source_1404.xlsx"
        assert src["sheet"] == "Source"
        assert src["row"] >= 3
        # Most real accounts remain unmapped at this stage (Phase 2 resolves them).
        assert len(result.unmapped_accounts) > 0

    @pytest.mark.parametrize("source_note", [None, "", "999"])
    @pytest.mark.parametrize("closing", [100, -100])
    def test_conflicting_mapping_refuses_build_without_partial_statements(
        self, session, source_note, closing
    ):
        year, source = _setup(session)
        _balance(session, year, source, "241001", closing, 3, source_note=source_note)
        first = _note(session, year, "19-1", "الف", "BS", "Liabilities")
        second = _note(session, year, "19-2", "ب", "BS", "Liabilities")
        _map(session, year, "241001", first)
        _map(session, year, "241001", second)
        session.flush()
        balance = session.scalar(select(LedgerBalance).where(LedgerBalance.year_id == year.id))
        with pytest.raises(StatementBuildError, match="مقصد یکتا") as exc:
            build_statements(session, year.id)
        assert "241001" in str(exc.value)
        assert "Source!3" in str(exc.value)
        statement = session.scalar(
            select(FinancialStatement).where(FinancialStatement.year_id == year.id)
        )
        assert statement is None
        assert balance.closing == Decimal(closing)

    def test_resolved_rows_have_disjoint_lineage_and_conserve_liability(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "241001", -700, 3, source_note="19-1")
        _balance(session, year, source, "241001", -300, 4, source_note="19-2")
        first = _note(session, year, "19-1", "الف", "BS", "Liabilities")
        second = _note(session, year, "19-2", "ب", "BS", "Liabilities")
        _map(session, year, "241001", first)
        _map(session, year, "241001", second)
        session.flush()
        raw = list(
            session.scalars(
                select(LedgerBalance)
                .where(LedgerBalance.year_id == year.id)
                .order_by(LedgerBalance.source_row)
            )
        )
        result = build_statements(session, year.id)
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        lines = {line.target_note_id: line for line in bs.lines}
        assert lines[first.id].mapped_total == Decimal(700)
        assert lines[second.id].mapped_total == Decimal(300)
        assert sum(line.mapped_total for line in lines.values()) == Decimal(1000)
        first_lineage = drill_down(session, lines[first.id].id)["accounts"]
        second_lineage = drill_down(session, lines[second.id].id)["accounts"]
        assert [row["source"]["row"] for row in first_lineage] == [3]
        assert [row["source_note"] for row in first_lineage] == ["19-1"]
        assert [row["source"]["row"] for row in second_lineage] == [4]
        assert [row["source_note"] for row in second_lineage] == ["19-2"]
        assert [row.closing for row in raw] == [Decimal(-700), Decimal(-300)]

    def test_repeated_rule_versions_for_same_note_do_not_duplicate_amount(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "241001", -100, 3)
        note = _note(session, year, "19", "پرداختنی", "BS", "Liabilities")
        _map(session, year, "241001", note)
        session.add(
            MappingRule(
                year_id=year.id,
                rule_key=f"241001->{note.id}",
                version=2,
                account_code="241001",
                target_note_id=note.id,
                mapping_type="closing",
            )
        )
        session.flush()
        result = build_statements(session, year.id)
        bs = next(s for s in result.statements if s.statement_type == StatementType.BALANCE_SHEET)
        line = next(line for line in bs.lines if line.target_note_id == note.id)
        assert line.mapped_total == Decimal(100)
        assert len(drill_down(session, line.id)["accounts"]) == 1
