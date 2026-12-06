"""Analysed-statement presentation surface (Q8 part 2 / F1-02)."""

from __future__ import annotations

import pytest

from aram_backend.domain.cashflow import CashflowLine
from aram_backend.domain.equity_rollforward import EquityMovement
from aram_backend.models import Company, FiscalYear
from aram_backend.services.analysis_view import (
    ANALYSIS_KEYS,
    AnalysisViewError,
    build_analysis_views,
)


def _year(session) -> int:
    company = Company(code="V1", name="شرکت نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    return year.id


def _line(amount: int, section: str = "operating") -> CashflowLine:
    return CashflowLine(
        label="فروش نقدی",
        note="6",
        section=section,
        amount_mr=amount,
        reason="documented",
        evidence="official",
    )


def test_absent_inputs_are_unavailable_not_zero(session):
    views = build_analysis_views(session, _year(session))
    assert [v.key for v in views] == list(ANALYSIS_KEYS)
    for view in views:
        assert view.available is False
        assert view.identity_ok is None  # not evaluated, never a false True
        assert "documented inputs" in view.reason


def test_cashflow_view_assembles_and_checks_closing_identity(session):
    year_id = _year(session)
    views = build_analysis_views(
        session,
        year_id,
        keys=("cashflow",),
        cashflow_lines=(_line(120), _line(-20)),
        opening_cash=100,
        fx_effect=3,
        expected_closing=203,
        actor="tester",
    )
    view = views[0]
    assert view.available is True
    assert view.identity_ok is True
    assert view.payload["net_operating"] == 100
    assert view.payload["closing_cash"] == 203
    assert len(view.payload["lines"]) == 2


def test_cashflow_identity_reports_false_when_expected_differs(session):
    views = build_analysis_views(
        session,
        _year(session),
        keys=("cashflow",),
        cashflow_lines=(_line(10),),
        opening_cash=5,
        expected_closing=999,
        actor="tester",
    )
    assert views[0].identity_ok is False


def test_equity_view_rolls_forward_without_movements(session):
    views = build_analysis_views(
        session,
        _year(session),
        keys=("equity",),
        equity_opening={"capital": 100, "retained": 50},
        actor="tester",
    )
    view = views[0]
    assert view.available is True
    assert view.identity_ok is True
    assert view.payload["rows"][0]["total"] == 150
    assert view.payload["movements"] == []


def test_equity_view_applies_documented_movements(session):
    views = build_analysis_views(
        session,
        _year(session),
        keys=("equity",),
        equity_opening={"capital": 100, "retained": 50},
        equity_movements=(
            EquityMovement(
                label="سود دوره", deltas={"retained": 20}, reason="documented", evidence="official"
            ),
        ),
        actor="tester",
    )
    view = views[0]
    assert view.identity_ok is True
    assert view.payload["rows"][-1]["total"] == 170


def test_unknown_key_is_rejected(session):
    with pytest.raises(AnalysisViewError, match="unknown analysis keys"):
        build_analysis_views(session, _year(session), keys=("balance-sheet",))


def test_missing_year_is_rejected(session):
    with pytest.raises(AnalysisViewError, match="does not exist"):
        build_analysis_views(session, 424242)


def test_analysis_endpoint_reports_unavailable_without_owner_inputs(api_client):
    """The product route never invents an analysed statement (F1-02)."""
    from aram_backend.database import get_session

    generator = api_client.app.dependency_overrides[get_session]()
    session = next(generator)
    try:
        year_id = _year(session)
        session.commit()
    finally:
        generator.close()
    resp = api_client.get(f"/api/v1/years/{year_id}/analysis")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [v["key"] for v in body["views"]] == ["cashflow", "equity"]
    for view in body["views"]:
        assert view["available"] is False
        assert view["identity_ok"] is None
        assert "documented inputs" in view["reason"]


def test_analysis_endpoint_rejects_unknown_key(api_client):
    from aram_backend.database import get_session

    generator = api_client.app.dependency_overrides[get_session]()
    session = next(generator)
    try:
        year_id = _year(session)
        session.commit()
    finally:
        generator.close()
    resp = api_client.get(f"/api/v1/years/{year_id}/analysis?keys=cashflow,bogus")
    assert resp.status_code == 422
    assert "unknown analysis keys" in resp.json()["detail"]


def test_unavailable_equity_is_reported_without_identity(session):
    """An unavailable analysis never reports a verdict (not evaluated != passed)."""
    views = build_analysis_views(session, _year(session), keys=("equity",))
    assert len(views) == 1
    assert views[0].available is False
    assert views[0].identity_ok is None
    assert views[0].payload == {}


def test_cashflow_without_opening_cash_is_unavailable(session):
    """Lines alone are not enough: the opening balance is a documented input too."""
    views = build_analysis_views(
        session, _year(session), keys=("cashflow",), cashflow_lines=(_line(1),)
    )
    assert views[0].available is False
    assert views[0].identity_ok is None


def test_invalid_cashflow_line_is_wrapped_not_swallowed(session):
    """A structurally invalid line surfaces as AnalysisViewError (fail loud)."""
    bogus = CashflowLine(
        label="نامعتبر",
        note="6",
        section="Operating",  # domains are lowercase; a bad section must raise
        amount_mr=1,
        reason="documented",
        evidence="official",
    )
    with pytest.raises(AnalysisViewError, match="cash flow"):
        build_analysis_views(
            session,
            _year(session),
            keys=("cashflow",),
            cashflow_lines=(bogus,),
            opening_cash=0,
        )
