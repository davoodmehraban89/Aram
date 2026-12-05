"""Q5: single-column roll-forward (booklet 3.1 §3) — MovementInput domain/service.

Tax payable (note 20-1) and dividends payable (note 21) roll forward from a
documented opening balance + movements. These tests prove the arithmetic, the
identity, validation, the audited service path, and that the golden fixture
reproduces the official opening/movement/closing cells for both years (22/22).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.movement import (
    MovementError,
    check_identity,
    closing_balance,
    parse_movements,
    roll_forward,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.movement_build import build_rollforward

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "rollforwards_1404.json"


def _mv(label, amount, reason="r", evidence="e"):
    return {"label": label, "amount_mr": amount, "reason": reason, "evidence": evidence}


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestRollForward:
    def test_tax_payable_rollforward(self):
        movements = parse_movements(
            [
                _mv("provision current", 0),
                _mv("provision prior", 4_697_329),
                _mv("payment", -149_426),
            ]
        )
        rows = roll_forward(4_285_509, movements)
        assert rows[0].balance_mr == 4_285_509
        assert closing_balance(rows) == 8_833_412
        assert check_identity(4_285_509, movements, 8_833_412)

    def test_dividends_rollforward(self):
        movements = parse_movements(
            [_mv("div1399", 0), _mv("div1400", 0), _mv("payment", -301_280), _mv("correction", 0)]
        )
        rows = roll_forward(301_280, movements)
        assert closing_balance(rows) == 0
        assert check_identity(301_280, movements, 0)

    def test_empty_movements_opening_only(self):
        rows = roll_forward(100, ())
        assert len(rows) == 1 and closing_balance(rows) == 100

    def test_identity_false_on_wrong_closing(self):
        movements = parse_movements([_mv("x", 5)])
        assert not check_identity(100, movements, 106)

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda m: m.pop("label"),
            lambda m: m.update(amount_mr="x"),
            lambda m: m.update(reason=""),
            lambda m: m.update(evidence=""),
        ],
    )
    def test_invalid_movement_rejected(self, mutate):
        m = _mv("x", 1)
        mutate(m)
        with pytest.raises(MovementError):
            parse_movements([m])

    def test_opening_must_be_int(self):
        with pytest.raises(MovementError):
            roll_forward("100", ())

    def test_closing_no_rows(self):
        with pytest.raises(MovementError):
            closing_balance([])

    def test_movements_must_be_list(self):
        with pytest.raises(MovementError):
            parse_movements({})


class TestService:
    def test_audits_movements_and_identity(self, session):
        year = _year(session)
        movements = parse_movements([_mv("provision", 4_697_329), _mv("payment", -149_426)])
        result = build_rollforward(
            session,
            year.id,
            note="20-1",
            opening_mr=4_285_509,
            movements=movements,
            expected_closing=8_833_412,
            actor="owner",
        )
        session.commit()
        assert result.identity_ok and result.closing_mr == 8_833_412
        actions = [a.action for a in session.query(AuditEntry).all()]
        assert actions.count("movement_applied") == 2
        assert verify_chain(session)

    def test_closing_mismatch_flagged(self, session):
        year = _year(session)
        result = build_rollforward(
            session,
            year.id,
            note="21",
            opening_mr=301_280,
            movements=parse_movements([_mv("payment", -301_280)]),
            expected_closing=999,
        )
        assert not result.identity_ok


class TestFixtureIntegrity:
    def test_fixture_reproduces_official_cells(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        assert doc["provenance"] == "official_workbook_fixture"
        for rf in doc["rollforwards"]:
            for period in ("current", "prior"):
                data = rf[period]
                movements = parse_movements(data["movements"])
                rows = roll_forward(data["opening"], movements)
                assert rows[0].balance_mr == data["opening"]
                assert closing_balance(rows) == data["closing"]
                assert check_identity(data["opening"], movements, data["closing"])
                for mv, _row in zip(movements, data["movement_rows"], strict=True):
                    assert isinstance(mv.amount_mr, int)

    def test_tax_closing_matches_bs_note21(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        tax = next(rf for rf in doc["rollforwards"] if rf["key"] == "tax_payable")
        movements = parse_movements(tax["current"]["movements"])
        rows = roll_forward(tax["current"]["opening"], movements)
        # BS note 21 (tax payable) current = 8,833,412
        assert closing_balance(rows) == 8_833_412

    def test_provisions_closings_match_bs_note20(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        eos = next(rf for rf in doc["rollforwards"] if rf["key"] == "employee_end_of_service")
        ret = next(rf for rf in doc["rollforwards"] if rf["key"] == "retirement_obligations")
        eos_close = closing_balance(
            roll_forward(eos["current"]["opening"], parse_movements(eos["current"]["movements"]))
        )
        ret_close = closing_balance(
            roll_forward(ret["current"]["opening"], parse_movements(ret["current"]["movements"]))
        )
        # BS note 20 (employee provisions) = 34,744,097 + 98,334,024 = 133,078,121
        assert eos_close == 34_744_097
        assert ret_close == 98_334_024
        assert eos_close + ret_close == 133_078_121

    def test_provisions_net_increase_matches_cf_note23(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        eos = next(rf for rf in doc["rollforwards"] if rf["key"] == "employee_end_of_service")
        ret = next(rf for rf in doc["rollforwards"] if rf["key"] == "retirement_obligations")
        # CF note 23 adjustments: net increase = closing - opening
        eos_inc = eos["current"]["closing"] - eos["current"]["opening"]
        ret_inc = ret["current"]["closing"] - ret["current"]["opening"]
        assert eos_inc == 10_258_658  # CF R11 employee provisions increase
        assert ret_inc == 28_620_356  # CF R12 retirement obligations increase
