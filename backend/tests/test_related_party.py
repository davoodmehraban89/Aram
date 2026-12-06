"""Q6: related-party registry (booklet 3.1 §3) — notes 27-2 / 27-3.

Per-party net = receivable + payable, split into net receivable / payable; grand
totals carry a documented Q0-1 residual. These tests prove the net arithmetic,
aggregation, residual reconciliation, the audited service path, and that the golden
fixture reproduces the official per-party and total cells.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.related_party import (
    PartyBalance,
    PartyTransaction,
    aggregate_balances,
    aggregate_transactions,
    net_balance,
    parse_balance,
    parse_transaction,
    party_net,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.related_party_build import build_related_party_note

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "related_parties_1404.json"


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestNetBalance:
    def test_receivable_only(self):
        n = net_balance(100, 0)
        assert n.net_mr == 100
        assert n.net_receivable_mr == 100
        assert n.net_payable_mr == 0

    def test_payable_only(self):
        n = net_balance(0, -50)
        assert n.net_mr == -50
        assert n.net_receivable_mr == 0
        assert n.net_payable_mr == -50

    def test_both_netted(self):
        n = net_balance(100, -30)
        assert n.net_mr == 70
        assert n.net_receivable_mr == 70
        assert n.net_payable_mr == 0

    def test_party_net_keeps_code(self):
        n = party_net(PartyBalance("899", 0, -720_800_623))
        assert n.party_code == "899"
        assert n.net_payable_mr == -720_800_623


class TestAggregation:
    def test_balance_totals(self):
        bs = [PartyBalance("a", 100, 0), PartyBalance("b", 0, -50)]
        t = aggregate_balances(bs)
        assert t.total_receivable_mr == 100
        assert t.total_payable_mr == -50
        assert t.total_net_receivable_mr == 100
        assert t.total_net_payable_mr == -50

    def test_residual_reconciles_net_totals(self):
        bs = [PartyBalance("a", 100, 0), PartyBalance("b", 0, -50)]
        t = aggregate_balances(bs, net_receivable_residual=1, net_payable_residual=1)
        assert t.total_net_receivable_mr == 101
        assert t.total_net_payable_mr == -49

    def test_transaction_totals(self):
        ts = [PartyTransaction("a", 10, 20), PartyTransaction("b", 5, 7)]
        t = aggregate_transactions(ts)
        assert t.total_transferred_assets_mr == 15
        assert t.total_services_mr == 27


class TestFixtureIntegrity:
    @pytest.fixture()
    def doc(self):
        return json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_per_party_net_matches_official(self, doc):
        for x in doc["balances"]["rows"]:
            n = party_net(parse_balance(x))
            assert n.net_receivable_mr == x["net_receivable_current"], x["name"]
            assert n.net_payable_mr == x["net_payable_current"], x["name"]

    def test_grand_totals_match_official(self, doc):
        bal = doc["balances"]
        bs = [parse_balance(x) for x in bal["rows"]]
        raw_nr = sum(party_net(b).net_receivable_mr for b in bs)
        raw_np = sum(party_net(b).net_payable_mr for b in bs)
        t = aggregate_balances(
            bs,
            net_receivable_residual=bal["total_net_receivable_current"] - raw_nr,
            net_payable_residual=bal["total_net_payable_current"] - raw_np,
        )
        assert t.total_receivable_mr == bal["total_receivable"]
        assert t.total_payable_mr == bal["total_payable"]
        assert t.total_net_receivable_mr == bal["total_net_receivable_current"]
        assert t.total_net_payable_mr == bal["total_net_payable_current"]

    def test_transaction_totals_match_official(self, doc):
        tx = doc["transactions"]
        ts = [parse_transaction(x) for x in tx["rows"]]
        t = aggregate_transactions(ts)
        assert t.total_transferred_assets_mr == tx["total_transferred_assets"]
        assert t.total_services_mr == tx["total_services"]

    def test_transferred_assets_matches_cf_note24(self, doc):
        tx = doc["transactions"]
        ts = [parse_transaction(x) for x in tx["rows"]]
        t = aggregate_transactions(ts)
        # CF note 24 non-cash transferred assets = 159,859,431
        assert t.total_transferred_assets_mr == 159_859_431


class TestService:
    def test_build_audits_and_chain(self, session):
        fy = _year(session)
        bs = (PartyBalance("a", 100, 0), PartyBalance("b", 0, -50))
        ts = (PartyTransaction("a", 10, 20),)
        result = build_related_party_note(session, fy.id, balances=bs, transactions=ts, actor="t")
        assert result.balance_totals.total_receivable_mr == 100
        assert result.transaction_totals.total_services_mr == 20
        entries = (
            session.query(AuditEntry)
            .filter(
                AuditEntry.action.in_(
                    ["related_party_balance_applied", "related_party_transaction_applied"]
                )
            )
            .all()
        )
        assert len(entries) == 3
        assert verify_chain(session)
