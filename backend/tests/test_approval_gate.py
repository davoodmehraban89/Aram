"""Audit #3/#4: approval gate must run ALL controls (esp. C-03) and block on ERROR.

Negative tests prove a year can never be approved while any control fails,
including the double-mapping case (C-03) flagged in the owner's line-by-line audit.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from aram_backend.domain.controls import BalanceRow, MappingTarget
from aram_backend.ingestion import register_source_document
from aram_backend.models import FiscalYearStatus
from aram_backend.services.approval import ApprovalError, approve_year, evaluate_controls
from aram_backend.services.audit import verify_chain
from test_statement_build import _balance, _map, _note, _setup


def _carry(session, year, source, code, opening, closing, row):
    """A ledger row with an explicit opening balance (C-05 needs carry-forward)."""
    from aram_backend.models import LedgerBalance

    movement = closing - opening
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
            opening=opening,
            debit=max(movement, Decimal(0)),
            credit=max(-movement, Decimal(0)),
            closing=closing,
        )
    )


def _balanced(session):
    """A **complete** year: all 15 controls can genuinely run and pass.

    Balances are carried forward from the prior year with no movement, so the
    trial balance, the balance-sheet equation, the equity identity, the IS result
    and the cash-flow identity all hold exactly. Account natures and the general
    parent codes are registered so C-11/C-15 have real inputs too.
    """
    from aram_backend.models import AccountVersion, FiscalYear
    from aram_backend.services.statement_build import build_statements

    year, source = _setup(session)
    prior = FiscalYear(company_id=year.company_id, year=year.year - 1)
    session.add(prior)
    session.flush()
    prior_source = register_source_document(
        session,
        year_id=prior.id,
        filename="source_1403.xlsx",
        document_type="general_ledger",
        content=b"prior-year-bytes",
    )
    session.flush()

    # (code, closing) — carried forward unchanged, so every movement is zero.
    carried = (("148348", 100), ("241001", -60), ("341001", -40))
    for i, (code, amount) in enumerate(carried, start=3):
        _carry(session, prior, prior_source, code, Decimal(0), Decimal(amount), i)
        _carry(session, year, source, code, Decimal(amount), Decimal(amount), i)
    # Zero-movement accounts give IS and CF real (empty) inputs to check.
    _carry(session, year, source, "541001", Decimal(0), Decimal(0), 6)
    _carry(session, year, source, "641001", Decimal(0), Decimal(0), 7)

    n_a = _note(session, year, "6", "نقد", "BS", "Assets")
    n_a.configuration_json = {**n_a.configuration_json, "role": "cash"}
    n_l = _note(session, year, "10", "پرداختنی", "BS", "Liabilities")
    n_e = _note(session, year, "12", "سرمایه", "BS", "Equity")
    n_e.configuration_json = {**n_e.configuration_json, "role": "retained_earnings"}
    n_rev = _note(session, year, "20", "درآمد", "IS", "Revenue")
    n_cf = _note(session, year, "23", "جریان نقد عملیاتی", "CF", "Operating")
    _map(session, year, "148348", n_a)
    _map(session, year, "241001", n_l)
    _map(session, year, "341001", n_e)
    _map(session, year, "541001", n_rev)
    _map(session, year, "641001", n_cf)

    for code in ("14", "24", "34", "54", "64", "148348", "241001", "341001", "541001", "641001"):
        session.add(AccountVersion(year_id=year.id, account_code=code, account_name=f"حساب {code}"))
    session.flush()
    build_statements(session, year.id)
    session.flush()
    return year, n_a


class TestApprovalNegative:
    def test_double_mapping_blocks_via_c03(self, session):
        # The exact audit concern: one account mapped to TWO notes must block.
        year, n_a = _balanced(session)
        n_a2 = _note(session, year, "6b", "نقد دوم", "BS", "Assets")
        _map(session, year, "148348", n_a2)  # second mapping for the same account
        session.flush()
        result = approve_year(session, year.id)
        assert not result.approved
        assert any(r.code == "C-03" for r in result.blocking)
        assert year.status == FiscalYearStatus.DRAFT

    def test_c01_violation_blocks(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        # Corrupt the closing so opening+debit-credit-closing != 0.
        from aram_backend.models import LedgerBalance

        b = session.query(LedgerBalance).filter_by(year_id=year.id).one()
        b.closing = Decimal(999)
        n = _note(session, year, "6", "نقد", "BS", "Assets")
        _map(session, year, "148348", n)
        session.flush()
        result = approve_year(session, year.id)
        assert not result.approved
        assert any(r.code == "C-01" for r in result.blocking)

    def test_c02_imbalance_blocks(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        _balance(session, year, source, "148349", 50, 4)  # no offsetting credit
        n = _note(session, year, "6", "نقد", "BS", "Assets")
        _map(session, year, "148348", n)
        _map(session, year, "148349", n)
        session.flush()
        result = approve_year(session, year.id)
        assert not result.approved
        assert any(r.code == "C-02" for r in result.blocking)

    def test_unmapped_blocks_via_c04(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        session.flush()
        result = approve_year(session, year.id)
        assert not result.approved
        assert any(r.code == "C-04" for r in result.blocking)

    def test_blocked_approval_is_audited_as_refused_and_stays_draft(self, session):
        # R2 decision (ADR-031): a refused approval is itself an auditable event.
        # The old expectation "no audit on block" hid who tried and what stopped
        # them; the year must still stay Draft and nothing may be approved.
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        session.flush()
        result = approve_year(session, year.id, actor="reviewer")
        session.commit()
        from aram_backend.models import AuditEntry

        assert not result.approved
        entries = session.query(AuditEntry).all()
        assert len(entries) == 1
        assert entries[0].action == "approve"
        assert entries[0].actor == "reviewer"
        # The log stores only a hash, so verify the refused payload by recomputing
        # it: the entry must commit to approved=False plus the blocking codes.
        from aram_backend.services.audit import _payload_hash, verify_chain

        expected = _payload_hash(
            "approve",
            "reviewer",
            year.id,
            {
                "approved": False,
                "blocking": [r.code for r in result.blocking],
                "unrun": [r.code for r in result.blocking if not r.ran],
            },
        )
        assert entries[0].payload_hash == expected
        assert verify_chain(session)
        assert year.status == FiscalYearStatus.DRAFT

    def test_non_draft_rejected(self, session):
        year, _ = _balanced(session)
        approve_year(session, year.id)
        session.commit()
        with pytest.raises(ApprovalError):
            approve_year(session, year.id)

    def test_nonexistent_year_rejected(self, session):
        with pytest.raises(ApprovalError):
            approve_year(session, 999999)


class TestApprovalPositive:
    def test_clean_ledger_approves_and_audits(self, session):
        year, _ = _balanced(session)
        result = approve_year(session, year.id, actor="reviewer")
        session.commit()
        assert result.approved
        assert result.blocking == ()
        assert year.status == FiscalYearStatus.APPROVED
        assert verify_chain(session)

    def test_locked_after_approval_is_immutable(self, session):
        year, _ = _balanced(session)
        approve_year(session, year.id)
        session.commit()
        year.status = FiscalYearStatus.LOCKED
        session.commit()
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError

        with pytest.raises(IntegrityError):
            session.execute(
                text("UPDATE ledger_balances SET debit = 1 WHERE year_id = :y"), {"y": year.id}
            )
        session.rollback()


class TestEvaluateControlsUsesMappings:
    """Prove mappings are actually passed to the controls (C-03/C-04)."""

    def _rows(self):
        return [BalanceRow(row_number=3, account_code="148348", opening=Decimal(0),
                           debit=Decimal(100), credit=Decimal(0), closing=Decimal(100))]

    def test_no_mappings_fails_c03_c04(self):
        results = {r.code: r for r in evaluate_controls(self._rows(), {})}
        assert not results["C-03"].passed
        assert not results["C-04"].passed

    def test_single_mapping_passes_c03_c04(self):
        mappings = {"148348": [MappingTarget(target="1")]}
        results = {r.code: r for r in evaluate_controls(self._rows(), mappings)}
        assert results["C-03"].passed
        assert results["C-04"].passed

    def test_double_mapping_fails_c03(self):
        mappings = {"148348": [MappingTarget(target="1"), MappingTarget(target="2")]}
        results = {r.code: r for r in evaluate_controls(self._rows(), mappings)}
        assert not results["C-03"].passed

    def test_valid_100_split_passes_c03(self):
        mappings = {
            "148348": [MappingTarget(target="1", weight=Decimal(60)),
                       MappingTarget(target="2", weight=Decimal(40))]
        }
        results = {r.code: r for r in evaluate_controls(self._rows(), mappings)}
        assert results["C-03"].passed
