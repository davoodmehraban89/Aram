"""Q7 part 2: owner disclosure notes (booklet 3.1 §3) — headcount 1-3 / tax 28-1.

Classification O (official-present, absent from ledger; owner-gated in real mode).
Headcount total = Σcategories; tax row total = Σcomponents; grand total = Σrows.
These tests prove the identities, the audited service path, and that the golden
fixture reproduces the official cells.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.disclosure_notes import (
    HeadcountRow,
    TaxDisputeRow,
    check_headcount,
    check_tax_dispute,
    headcount_table,
    parse_headcount_row,
    parse_tax_row,
    tax_dispute_table,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.disclosure_notes_build import build_disclosure_notes

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "disclosure_notes_1404.json"


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestHeadcount:
    def test_total_identity(self):
        rows = [HeadcountRow("official", 100, 90), HeadcountRow("contract", 20, 15)]
        t = headcount_table(rows)
        assert t.total_current == 120
        assert t.total_prior == 105
        assert check_headcount(t, 120, 105)

    def test_check_fails_on_bad_total(self):
        rows = [HeadcountRow("official", 100, 90)]
        t = headcount_table(rows)
        assert not check_headcount(t, 999, 90)


class TestTaxDisputes:
    def test_row_and_grand_identities(self):
        rows = [
            TaxDisputeRow("1400", (10, 20, 0, 5, 0), 35),
            TaxDisputeRow("1401", (15, 25, 1, 6, 0), 47),
        ]
        t = tax_dispute_table(rows)
        assert t.grand_total_mr == 82
        assert t.component_totals == (25, 45, 1, 11, 0)
        assert t.rows_ok
        assert check_tax_dispute(t, 82, (25, 45, 1, 11, 0))

    def test_row_identity_failure(self):
        rows = [TaxDisputeRow("1400", (10, 20, 0, 5, 0), 999)]
        t = tax_dispute_table(rows)
        assert not t.rows_ok


class TestFixtureIntegrity:
    @pytest.fixture()
    def doc(self):
        return json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_headcount_identities(self, doc):
        hc = doc["headcount"]
        rows = [parse_headcount_row(x) for x in hc["rows"]]
        t = headcount_table(rows)
        assert check_headcount(t, hc["total"]["current"], hc["total"]["prior"])

    def test_headcount_total_value(self, doc):
        rows = [parse_headcount_row(x) for x in doc["headcount"]["rows"]]
        t = headcount_table(rows)
        assert t.total_current == 5464
        assert t.total_prior == 5475

    def test_tax_identities(self, doc):
        tx = doc["tax_disputes"]
        rows = [parse_tax_row(x) for x in tx["rows"]]
        t = tax_dispute_table(rows)
        assert check_tax_dispute(t, tx["total"]["total_mr"], tuple(tx["total"]["components"]))

    def test_tax_grand_total_value(self, doc):
        rows = [parse_tax_row(x) for x in doc["tax_disputes"]["rows"]]
        assert tax_dispute_table(rows).grand_total_mr == 49_046_774


class TestService:
    def test_build_audits_and_chain(self, session):
        fy = _year(session)
        hrows = (HeadcountRow("official", 100, 90),)
        trows = (TaxDisputeRow("1400", (10, 20, 0, 5, 0), 35),)
        result = build_disclosure_notes(
            session, fy.id, headcount_rows=hrows, tax_rows=trows, actor="t"
        )
        assert result.headcount.total_current == 100
        assert result.tax_disputes.grand_total_mr == 35
        entries = (
            session.query(AuditEntry)
            .filter(AuditEntry.action.in_(["headcount_row_applied", "tax_dispute_row_applied"]))
            .all()
        )
        assert len(entries) == 2
        assert verify_chain(session)
