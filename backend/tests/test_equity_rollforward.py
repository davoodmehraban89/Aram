"""Q4: equity roll-forward (booklet 3.1 §3) — domain, service, fixture integrity.

The EQ statement is a roll-forward of documented opening components + movements.
These tests prove the arithmetic, the C-09 identity, the C-08 retained-change link,
the audited service path, and that the golden fixture reproduces the official EQ
balance rows 24/24.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.equity_rollforward import (
    COMPONENTS,
    EquityRollforwardError,
    check_identity,
    parse_movements,
    retained_change,
    roll_forward,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.equity_build import build_equity_rollforward

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "equity_1404.json"


def _mv(label, deltas, reason="r", evidence="e"):
    return {"label": label, "deltas": deltas, "reason": reason, "evidence": evidence}


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestRollForward:
    def test_running_balances_and_total(self):
        opening = {"capital": 20_000_000, "retained": -73_020_980, "legal_reserve": 1_614}
        movements = parse_movements(
            [
                _mv("restatement", {"retained": -37_205_593}),
                _mv("net_loss", {"retained": -79_368_898}),
            ]
        )
        rows = roll_forward(opening, movements)
        assert len(rows) == 3
        assert rows[0].balances["retained"] == -73_020_980
        assert rows[1].balances["retained"] == -110_226_573
        assert rows[2].balances["retained"] == -189_595_471
        assert rows[2].total == 20_000_000 + 1_614 - 189_595_471
        assert check_identity(rows)

    def test_capital_reclass_nets_to_zero_total(self):
        opening = {"capital": 20_000_000, "capital_increase": 14_069_826, "retained": -100}
        movements = parse_movements(
            [
                _mv("increase", {"capital": 14_069_826, "capital_increase": -14_069_826}),
                _mv("reduction", {"capital": -14_069_826, "retained": 14_069_826}),
            ]
        )
        rows = roll_forward(opening, movements)
        assert rows[-1].balances["capital"] == 20_000_000
        assert rows[-1].balances["capital_increase"] == 0
        assert rows[-1].balances["retained"] == 14_069_726
        # each reclass movement has zero total effect
        assert movements[0].total() == 0 and movements[1].total() == 0

    def test_retained_change_c08(self):
        opening = {"retained": -124_518_176}
        movements = parse_movements([_mv("net_loss_current", {"retained": -79_368_898})])
        rows = roll_forward(opening, movements)
        assert retained_change(rows, "opening", "net_loss_current") == -79_368_898

    def test_unknown_component_rejected(self):
        with pytest.raises(EquityRollforwardError):
            parse_movements([_mv("bad", {"bogus": 1})])
        with pytest.raises(EquityRollforwardError):
            roll_forward({"bogus": 1}, ())

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda m: m.pop("label"),
            lambda m: m.update(deltas={"retained": "x"}),
            lambda m: m.update(reason=""),
            lambda m: m.update(evidence=""),
            lambda m: m.update(deltas=[]),
        ],
    )
    def test_invalid_movement_rejected(self, mutate):
        m = _mv("x", {"retained": 1})
        mutate(m)
        with pytest.raises(EquityRollforwardError):
            parse_movements([m])

    def test_retained_change_missing_label(self):
        rows = roll_forward({"retained": 0}, ())
        with pytest.raises(EquityRollforwardError):
            retained_change(rows, "opening", "absent")


class TestService:
    def test_audits_movements_and_identity(self, session):
        year = _year(session)
        movements = parse_movements(
            [
                _mv("restatement", {"retained": -37_205_593}),
                _mv("net_loss", {"retained": -79_368_898}),
            ]
        )
        result = build_equity_rollforward(
            session,
            year.id,
            opening={"capital": 20_000_000, "retained": -73_020_980},
            movements=movements,
            actor="owner",
        )
        session.commit()
        assert result.identity_ok
        assert len(result.rows) == 3
        actions = [a.action for a in session.query(AuditEntry).all()]
        assert actions.count("equity_movement_applied") == 2
        assert verify_chain(session)

    def test_empty_movements_opening_only(self, session):
        year = _year(session)
        result = build_equity_rollforward(
            session, year.id, opening={"capital": 20_000_000}, movements=()
        )
        assert len(result.rows) == 1 and result.identity_ok


class TestFixtureIntegrity:
    def test_fixture_reproduces_official_balances(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        assert doc["provenance"] == "official_workbook_fixture"
        opening = {k: v for k, v in doc["opening"].items() if k in COMPONENTS}
        rows = roll_forward(opening, parse_movements(doc["movements"]))
        by_label = {r.label: r for r in rows}
        for label, meta in doc["balance_rows"].items():
            row = by_label[label]
            official = doc["official_balances"][str(meta["row"])]
            for comp in COMPONENTS:
                assert row.balances.get(comp, 0) == official[comp], (label, comp)
            assert row.total == official["total"], label
        assert check_identity(rows)

    def test_c08_current_net_loss(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        rows = roll_forward(
            {k: v for k, v in doc["opening"].items() if k in COMPONENTS},
            parse_movements(doc["movements"]),
        )
        assert retained_change(rows, "capital_reduction", "net_loss_current") == -79_368_898
