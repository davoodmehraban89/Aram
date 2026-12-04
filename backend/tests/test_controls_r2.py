"""R2: C-05..C-15 — a positive and a negative case for every control.

Plus the booklet 2.1 rule: a control that cannot run reports «اجرا نشد: دلیل» and
blocks approval; approval is only possible when the whole ERROR set has run and
passed.
"""

from __future__ import annotations

from decimal import Decimal

from aram_backend.domain.controls import (
    BalanceRow,
    ControlContext,
    EquityMovement,
    MappingTarget,
    OfficialComparison,
    check_c05,
    check_c06,
    check_c07,
    check_c08,
    check_c09,
    check_c10,
    check_c11,
    check_c12,
    check_c13,
    check_c14,
    check_c15,
    run_controls,
)
from aram_backend.services.approval import approve_year
from aram_backend.services.control_context import build_control_context
from test_approval_gate import _balanced, _carry
from test_statement_build import _setup

D = Decimal


def _row(code, opening, closing, debit=None, credit=None, row=1):
    move = closing - opening
    return BalanceRow(
        row_number=row,
        account_code=code,
        opening=opening,
        debit=debit if debit is not None else max(move, D(0)),
        credit=credit if credit is not None else max(-move, D(0)),
        closing=closing,
    )


class TestC05PriorYear:
    def test_matching_carry_forward_passes(self):
        rows = [_row("148348", D(100), D(150))]
        assert check_c05(rows, {"148348": D(100)}).passed

    def test_mismatched_opening_fails(self):
        rows = [_row("148348", D(90), D(150))]
        result = check_c05(rows, {"148348": D(100)})
        assert not result.passed and result.severity == "ERROR"
        assert result.affected == ("148348",)

    def test_missing_prior_year_is_unrun_and_blocking(self):
        result = check_c05([_row("148348", D(0), D(1))], None)
        assert not result.passed and not result.ran
        assert result.message_fa.startswith("اجرا نشد:")


class TestC06BalanceEquation:
    def test_equation_holds(self):
        assert check_c06({"Assets": D(100), "Liabilities": D(60), "Equity": D(40)}).passed

    def test_equation_violated(self):
        result = check_c06({"Assets": D(100), "Liabilities": D(60), "Equity": D(30)})
        assert not result.passed and result.severity == "ERROR"

    def test_missing_section_is_unrun(self):
        result = check_c06({"Assets": D(100)})
        assert not result.ran and "بخش‌های غایب" in result.message_fa


class TestC07NoteVsLine:
    def test_note_equals_line(self):
        assert check_c07({"BS:6": D(100)}, {"BS:6": D(100)}).passed

    def test_note_differs_from_line(self):
        result = check_c07({"BS:6": D(100)}, {"BS:6": D(99)})
        assert not result.passed and result.affected == ("BS:6",)

    def test_missing_inputs_unrun(self):
        assert not check_c07(None, {"BS:6": D(1)}).ran


class TestC08ProfitVsRetained:
    def test_profit_equals_retained_change(self):
        assert check_c08(D(50), D(50)).passed

    def test_explicit_adjustment_is_respected(self):
        assert check_c08(D(50), D(40), D(10)).passed

    def test_unexplained_difference_fails(self):
        result = check_c08(D(50), D(40))
        assert not result.passed and result.severity == "ERROR"

    def test_missing_input_unrun(self):
        assert not check_c08(None, D(0)).ran


class TestC09EquityIdentity:
    def test_opening_plus_changes_equals_closing(self):
        moves = (EquityMovement("EQ:12", D(40), D(10), D(50)),)
        assert check_c09(moves).passed

    def test_identity_violated(self):
        result = check_c09((EquityMovement("EQ:12", D(40), D(10), D(55)),))
        assert not result.passed and result.affected == ("EQ:12",)

    def test_no_equity_rows_is_unrun(self):
        assert not check_c09(()).ran


class TestC10CashFlow:
    def test_net_change_matches_cash_movement(self):
        assert check_c10(D(20), D(100), D(120)).passed

    def test_mismatch_fails(self):
        result = check_c10(D(20), D(100), D(130))
        assert not result.passed and result.severity == "ERROR"

    def test_missing_cash_unrun(self):
        assert not check_c10(D(20), None, D(120)).ran


class TestC11Hierarchy:
    def test_parent_exists_and_children_sum(self):
        rows = [_row("14", D(0), D(100), row=1), _row("148348", D(0), D(100), row=2)]
        assert check_c11(rows, frozenset({"14", "148348"})).passed

    def test_missing_parent_fails(self):
        result = check_c11([_row("148348", D(0), D(100))], frozenset({"148348"}))
        assert not result.passed and result.affected == ("148348",)

    def test_children_not_summing_to_parent_fails(self):
        rows = [_row("14", D(0), D(100), row=1), _row("148348", D(0), D(90), row=2)]
        result = check_c11(rows, frozenset({"14", "148348"}))
        assert not result.passed and "14" in result.affected

    def test_no_chart_is_unrun(self):
        assert not check_c11([_row("148348", D(0), D(1))], None).ran


class TestC12NoteCoverage:
    def test_every_note_mapped_and_no_dangling(self):
        assert check_c12({"148348": [MappingTarget("1")]}, frozenset({"1"})).passed

    def test_unmapped_note_fails(self):
        result = check_c12({"148348": [MappingTarget("1")]}, frozenset({"1", "2"}))
        assert not result.passed and "2" in result.affected

    def test_mapping_to_missing_note_fails(self):
        result = check_c12({"148348": [MappingTarget("9")]}, frozenset({"1"}))
        assert not result.passed and "9" in result.affected


class TestC13Official:
    def test_matching_official_passes(self):
        official = (OfficialComparison("BS:6", D(100), D(100)),)
        assert check_c13(official).passed

    def test_difference_is_info_in_ui(self):
        result = check_c13((OfficialComparison("BS:6", D(100), D(90)),), "ui")
        assert not result.passed and result.severity == "INFO"

    def test_difference_is_error_in_ci(self):
        result = check_c13((OfficialComparison("BS:6", D(100), D(90)),), "ci")
        assert not result.passed and result.severity == "ERROR"


class TestC14SuddenChange:
    def test_small_change_passes(self):
        rows = [_row("148348", D(100), D(110))]
        assert check_c14(rows, {"148348": D(100)}).passed

    def test_large_change_warns_not_blocks(self):
        rows = [_row("148348", D(100), D(300))]
        result = check_c14(rows, {"148348": D(100)})
        assert not result.passed and result.severity == "WARN"

    def test_threshold_is_configurable(self):
        rows = [_row("148348", D(100), D(300))]
        assert check_c14(rows, {"148348": D(100)}, D(500)).passed


class TestC15Nature:
    def test_balance_matches_nature(self):
        rows = [_row("148348", D(0), D(100))]
        assert check_c15(rows, {"148348": "debit"}).passed

    def test_credit_balance_on_debit_account_warns(self):
        rows = [_row("148348", D(0), D(-100))]
        result = check_c15(rows, {"148348": "debit"})
        assert not result.passed and result.severity == "WARN"

    def test_persian_nature_is_recognised(self):
        rows = [_row("241001", D(0), D(-60))]
        assert check_c15(rows, {"241001": "بستانکار"}).passed

    def test_no_natures_is_unrun(self):
        assert not check_c15([_row("148348", D(0), D(1))], None).ran


class TestFullSet:
    def test_fifteen_controls_always_present(self):
        results = run_controls([], {})
        assert len(results) == 15
        assert [r.code for r in results] == [f"C-{i:02d}" for i in range(1, 16)]

    def test_unrun_error_controls_block(self):
        results = run_controls([], {})
        blocking = [r.code for r in results if r.severity == "ERROR" and not r.passed]
        assert "C-05" in blocking and "C-13" not in blocking  # C-13 is INFO in UI

    def test_failing_warn_is_not_a_blocking_severity(self):
        # A 200% jump trips C-14 (WARN); nothing about it may be ERROR severity.
        rows = [_row("148348", D(100), D(300), row=1), _row("241001", D(-100), D(-300), row=2)]
        results = run_controls(rows, {}, ControlContext(prior_closing={"148348": D(100), "241001": D(-100)}))
        c14 = next(r for r in results if r.code == "C-14")
        assert not c14.passed and c14.severity == "WARN"
        blocking = {r.code for r in results if r.severity == "ERROR" and not r.passed}
        assert "C-14" not in blocking and "C-15" not in blocking


class TestApprovalRejectsIncompleteControls:
    def test_year_without_prior_or_statements_cannot_be_approved(self, session):
        year, _ = _setup(session)
        result = approve_year(session, year.id)
        assert not result.approved
        codes = {r.code for r in result.blocking}
        assert {"C-05", "C-06", "C-09", "C-10"}.issubset(codes)
        assert all(r.message_fa.startswith("اجرا نشد:") or not r.ran for r in result.blocking
                   if r.code in {"C-05", "C-06"})

    def test_complete_year_passes_all_fifteen(self, session):
        year, _ = _balanced(session)
        ctx = build_control_context(session, year.id)
        assert ctx.prior_closing is not None and ctx.bs_sections is not None
        result = approve_year(session, year.id, actor="reviewer")
        session.commit()
        assert result.approved, [r.message_fa for r in result.controls if not r.passed]
        assert len(result.controls) == 15
        assert all(r.ran for r in result.controls if r.severity == "ERROR")

    def test_broken_equity_identity_blocks_a_otherwise_clean_year(self, session):
        year, cash_note = _balanced(session)
        # Corrupt one equity balance so opening + changes != closing.
        from sqlalchemy import select

        from aram_backend.models import LedgerBalance

        eq = session.scalar(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year.id, LedgerBalance.account_full_code == "341001"
            )
        )
        eq.closing = eq.closing - D(5)
        session.flush()
        result = approve_year(session, year.id)
        assert not result.approved
        assert any(r.code == "C-09" for r in result.blocking)


class TestPreflightApi:
    """Acceptance (R2): the preflight endpoint shows all 15 controls."""

    def _year(self, api_client):
        return api_client.post(
            "/api/v1/companies", json={"code": "R2", "name": "شرکت", "year": 1404}
        ).json()["year_id"]

    def test_preflight_returns_fifteen_controls_with_ran_flags(self, api_client):
        year_id = self._year(api_client)
        response = api_client.get(f"/api/v1/years/{year_id}/preflight")
        assert response.status_code == 200, response.text
        body = response.json()
        assert [c["code"] for c in body["controls"]] == [f"C-{i:02d}" for i in range(1, 16)]
        assert all("ran" in c for c in body["controls"])
        assert body["can_approve"] is False
        unrun = [c for c in body["controls"] if not c["ran"]]
        assert unrun and all(c["message_fa"].startswith("اجرا نشد:") for c in unrun)

    def test_approval_is_rejected_when_error_controls_did_not_run(self, api_client):
        year_id = self._year(api_client)
        response = api_client.post(f"/api/v1/years/{year_id}/approve", json={})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["approved"] is False
        assert {"C-05", "C-06"} <= {b["code"] for b in body["blocking"]}


class TestCompleteYearThroughApi:
    """The public API alone must be enough to reach an approvable year (R2)."""

    def test_all_fifteen_run_and_approval_succeeds(self, api_client):
        from helpers_complete_year import complete_year_via_api

        year_id, _ = complete_year_via_api(api_client)
        pre = api_client.get(f"/api/v1/years/{year_id}/preflight").json()
        assert len(pre["controls"]) == 15
        errors = [c for c in pre["controls"] if c["severity"] == "ERROR"]
        assert all(c["ran"] for c in errors), [c for c in errors if not c["ran"]]
        assert pre["can_approve"] is True, [c for c in pre["controls"] if not c["passed"]]
        approved = api_client.post(f"/api/v1/years/{year_id}/approve", json={})
        assert approved.status_code == 200, approved.text
        assert approved.json()["approved"] is True

    def test_duplicate_year_is_refused(self, api_client):
        created = api_client.post(
            "/api/v1/companies", json={"code": "DY", "name": "x", "year": 1404}
        ).json()
        again = api_client.post(
            f"/api/v1/companies/{created['company_id']}/years", json={"year": 1404}
        )
        assert again.status_code == 422

    def test_note_role_round_trips(self, api_client):
        from helpers_complete_year import complete_year_via_api

        year_id, notes = complete_year_via_api(api_client)
        listed = api_client.get(f"/api/v1/years/{year_id}/notes").json()["notes"]
        by_id = {n["note_id"]: n for n in listed}
        assert by_id[notes["cash"]]["role"] == "cash"
        assert by_id[notes["equity"]]["role"] == "retained_earnings"
        assert by_id[notes["payable"]]["role"] is None

    def test_invalid_note_role_is_refused(self, api_client):
        year_id = api_client.post(
            "/api/v1/companies", json={"code": "NR", "name": "x", "year": 1404}
        ).json()["year_id"]
        bad = api_client.post(
            f"/api/v1/years/{year_id}/notes",
            json={
                "note_number": "1",
                "title": "x",
                "statement": "BS",
                "section": "Assets",
                "role": "guessed",
            },
        )
        assert bad.status_code == 422


class TestReclassifiedRowsAgreeWithTheEngine:
    """C-06/C-07 must use the same figure `build_statements` uses.

    A reclassified source row carries `statement_balance` instead of CLOSING.
    Both engines must prefer it and apply the section sign exactly once,
    otherwise the control compares two different rules and invents a difference.
    """

    def test_display_prefers_the_reclassified_figure_then_signs_it(self):
        # ADR-032: statement_balance is debit-positive like CLOSING, so the
        # section sign applies to it too (measured: BS 16/16 vs official 1404).
        row = BalanceRow(1, "241001", D(0), D(0), D(0), D(0), statement_balance=D(-250))
        assert row.display(D(1)) == D(-250)
        assert row.display(D(-1)) == D(250)

    def test_display_signs_ordinary_closing(self):
        row = BalanceRow(1, "241001", D(0), D(0), D(60), D(-60))
        assert row.display(D(-1)) == D(60)

    def test_context_and_engine_agree_on_a_reclassified_row(self, session):
        from sqlalchemy import select

        from aram_backend.models import LedgerBalance, StatementLine
        from aram_backend.services.statement_build import build_statements
        from test_statement_build import _map, _note, _setup

        year, source = _setup(session)
        _carry(session, year, source, "148348", D(0), D(0), 3)
        row = session.scalar(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year.id, LedgerBalance.account_full_code == "148348"
            )
        )
        row.statement_balance = D(777)
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _map(session, year, "148348", note)
        session.flush()
        build_statements(session, year.id)
        session.flush()

        line = session.scalar(select(StatementLine).where(StatementLine.target_note_id == note.id))
        ctx = build_control_context(session, year.id)
        assert line.mapped_total == D(777)
        assert ctx.note_totals["BS:6"] == D(777)
        assert ctx.line_totals["BS:6"] == D(777)
        assert check_c07(ctx.note_totals, ctx.line_totals).passed
