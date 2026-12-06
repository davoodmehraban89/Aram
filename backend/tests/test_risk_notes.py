"""Q7: financial-risk notes (booklet 3.1 §3) — 25-5 liquidity / 25-4 credit / 26 FX.

Maturity row total = sum(buckets); grand total = sum(rows) and per-bucket sums.
Credit-risk receivables aggregate to a grand total. These tests prove the identities,
aggregation, the audited service path, and that the golden fixture reproduces the
official cells with BS cross-checks.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.risk_notes import (
    CreditRiskRow,
    MaturityRow,
    aggregate_credit,
    check_maturity,
    maturity_table,
    parse_credit_row,
    parse_maturity_row,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.risk_notes_build import build_risk_notes

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "risk_notes_1404.json"


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestMaturity:
    def test_row_and_grand_totals(self):
        rows = [
            MaturityRow("trade", (0, 0, 100, 200, 0), 300),
            MaturityRow("tax", (50, 0, 0, 0, 0), 50),
        ]
        t = maturity_table(rows)
        assert t.grand_total_mr == 350
        assert t.bucket_totals == (50, 0, 100, 200, 0)
        assert t.rows_ok

    def test_check_maturity_pass(self):
        rows = [MaturityRow("trade", (0, 0, 100, 200, 0), 300)]
        t = maturity_table(rows)
        assert check_maturity(t, 300, (0, 0, 100, 200, 0))

    def test_check_maturity_fail_on_bad_grand(self):
        rows = [MaturityRow("trade", (0, 0, 100, 200, 0), 300)]
        t = maturity_table(rows)
        assert not check_maturity(t, 999, (0, 0, 100, 200, 0))

    def test_row_identity_failure(self):
        rows = [MaturityRow("bad", (0, 0, 100, 200, 0), 999)]
        t = maturity_table(rows)
        assert not t.rows_ok


class TestCredit:
    def test_aggregate(self):
        rows = [
            CreditRiskRow("a", "A", 100, 100, 0),
            CreditRiskRow("b", "B", 50, 50, 5),
        ]
        t = aggregate_credit(rows)
        assert t.total_mr == 150
        assert t.past_due_mr == 150
        assert t.impairment_mr == 5


class TestFixtureIntegrity:
    @pytest.fixture()
    def doc(self):
        return json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_liquidity_identities(self, doc):
        liq = doc["liquidity"]
        rows = [parse_maturity_row(x) for x in liq["rows"]]
        t = maturity_table(rows)
        assert check_maturity(t, liq["total"]["total_mr"], tuple(liq["total"]["buckets"]))

    def test_liquidity_grand_total(self, doc):
        rows = [parse_maturity_row(x) for x in doc["liquidity"]["rows"]]
        t = maturity_table(rows)
        assert t.grand_total_mr == 784_489_608

    def test_liquidity_tax_row_matches_bs_note21(self, doc):
        tax = next(x for x in doc["liquidity"]["rows"] if "مالیات" in x["label"])
        assert tax["total_mr"] == 8_833_412

    def test_credit_totals_match_official(self, doc):
        cr = doc["credit_risk"]
        rows = [parse_credit_row(x) for x in cr["rows"]]
        t = aggregate_credit(rows)
        assert t.total_mr == cr["total"]["total_mr"]
        assert t.past_due_mr == cr["total"]["past_due_mr"]
        assert t.impairment_mr == cr["total"]["impairment_mr"]

    def test_credit_total_value(self, doc):
        rows = [parse_credit_row(x) for x in doc["credit_risk"]["rows"]]
        assert aggregate_credit(rows).total_mr == 1_570_671


class TestService:
    def test_build_audits_and_chain(self, session):
        fy = _year(session)
        mrows = (MaturityRow("trade", (0, 0, 100, 200, 0), 300),)
        crows = (CreditRiskRow("a", "A", 100, 100, 0),)
        result = build_risk_notes(session, fy.id, maturity_rows=mrows, credit_rows=crows, actor="t")
        assert result.maturity.grand_total_mr == 300
        assert result.credit_totals.total_mr == 100
        entries = (
            session.query(AuditEntry)
            .filter(AuditEntry.action.in_(["liquidity_row_applied", "credit_risk_row_applied"]))
            .all()
        )
        assert len(entries) == 2
        assert verify_chain(session)
