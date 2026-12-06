"""Analysed-statement presentation surface (Q8 part 2 / F1-02)."""

from __future__ import annotations

import pytest

from aram_backend.domain.asset_matrix import AssetBlock, AssetColumn
from aram_backend.domain.cashflow import CashflowLine
from aram_backend.domain.disclosure_notes import HeadcountRow, TaxDisputeRow
from aram_backend.domain.equity_rollforward import EquityMovement
from aram_backend.domain.movement import MovementInput
from aram_backend.domain.ppe_subnotes import OwnershipRow, WarehouseRegion
from aram_backend.domain.related_party import PartyBalance, PartyTransaction
from aram_backend.domain.risk_notes import CreditRiskRow, MaturityRow
from aram_backend.models import Company, FiscalYear
from aram_backend.services.analysis_view import (
    ANALYSIS_KEYS,
    OWNER_GATED_KEYS,
    AnalysisViewError,
    OwnerGatedInputs,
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


# ------------------------------------------------- owner-gated notes (Q8 part 4)
def _mv(amount: int, label: str = "افزایش") -> MovementInput:
    return MovementInput(label=label, amount_mr=amount, reason="documented", evidence="official")


def test_owner_gated_notes_are_unavailable_without_inputs(session):
    views = build_analysis_views(session, _year(session), keys=OWNER_GATED_KEYS)
    assert [v.key for v in views] == list(OWNER_GATED_KEYS)
    for view in views:
        assert view.available is False
        assert view.identity_ok is None
        assert "owner-gated" in view.reason


def test_owner_gated_rejects_a_non_demo_provenance(session):
    """A production provenance must never be satisfied by a fixture (ADR-043)."""
    inputs = OwnerGatedInputs(
        provenance="owner_approved",
        rollforward={"note": "10", "opening_mr": 0, "movements": ()},
    )
    with pytest.raises(AnalysisViewError, match="not a demo fixture"):
        build_analysis_views(session, _year(session), keys=("rollforward",), owner_gated=inputs)


def test_rollforward_view_audits_and_checks_identity(session):
    inputs = OwnerGatedInputs(
        provenance="official_workbook_fixture",
        rollforward={
            "note": "10",
            "opening_mr": 100,
            "movements": (_mv(20), _mv(-5, "کاهش")),
            "expected_closing": 115,
        },
    )
    view = build_analysis_views(
        session, _year(session), keys=("rollforward",), owner_gated=inputs, actor="tester"
    )[0]
    assert view.available is True
    assert view.identity_ok is True
    assert view.payload["closing_mr"] == 115
    assert view.payload["provenance"] == "official_workbook_fixture"
    assert [r["label"] for r in view.payload["rows"]][0] == "opening"


def test_asset_matrix_view_reports_book_value(session):
    block_cost = AssetBlock(opening_mr=100, movements=(_mv(10),), closing_mr=110)
    block_dep = AssetBlock(opening_mr=30, movements=(_mv(5),), closing_mr=35)
    inputs = OwnerGatedInputs(
        provenance="demo",
        asset_matrix={
            "note": "10",
            "columns": (AssetColumn(key="land", label="زمین", cost=block_cost, dep=block_dep),),
        },
    )
    view = build_analysis_views(
        session, _year(session), keys=("asset_matrix",), owner_gated=inputs, actor="tester"
    )[0]
    assert view.available is True
    assert view.identity_ok is True
    assert view.payload["total_cost_mr"] == 110
    assert view.payload["total_book_value_mr"] == 75


def test_related_party_view_totals(session):
    inputs = OwnerGatedInputs(
        provenance="demo",
        related_party={
            "balances": (PartyBalance(party_code="P1", receivable_mr=100, payable_mr=-40),),
            "transactions": (
                PartyTransaction(party_code="P1", transferred_assets_mr=50, services_mr=20),
            ),
        },
    )
    view = build_analysis_views(
        session, _year(session), keys=("related_party",), owner_gated=inputs
    )[0]
    assert view.available is True
    assert view.payload["receivable_mr"] == 100
    assert view.payload["transferred_assets_mr"] == 50
    assert view.payload["services_mr"] == 20


def test_risk_view_reports_totals(session):
    inputs = OwnerGatedInputs(
        provenance="demo",
        risk={
            "maturity_rows": (
                MaturityRow(
                    label="وام",
                    buckets=(10, 20, 0, 0, 0),
                    total_mr=30,
                ),
            ),
            "credit_rows": (
                CreditRiskRow(code="1", name="مشتری", total_mr=30, past_due_mr=5, impairment_mr=1),
            ),
        },
    )
    view = build_analysis_views(session, _year(session), keys=("risk",), owner_gated=inputs)[0]
    assert view.available is True
    assert view.payload["liquidity_total_mr"] == 30
    assert view.payload["credit_total_mr"] == 30


def test_disclosure_view_reports_headcount_and_tax(session):
    inputs = OwnerGatedInputs(
        provenance="demo",
        disclosure={
            "headcount_rows": (HeadcountRow(label="کارمند", current=10, prior=8),),
            "tax_rows": (TaxDisputeRow(year="1403", components=(10, 20), total_mr=30),),
        },
    )
    view = build_analysis_views(session, _year(session), keys=("disclosure",), owner_gated=inputs)[
        0
    ]
    assert view.available is True
    assert view.payload["headcount_total_current"] == 10
    assert view.payload["tax_grand_total_mr"] == 30


def test_ppe_view_reports_warehouse_and_ownership(session):
    inputs = OwnerGatedInputs(
        provenance="demo",
        ppe={
            "regions": (WarehouseRegion(code="1", label="منطقه یک", current=100, prior=80),),
            "transit_current": 5,
            "transit_prior": 4,
            "ownership_rows": (OwnershipRow(label="زمین", current=10.5, prior=10.5),),
        },
    )
    view = build_analysis_views(session, _year(session), keys=("ppe",), owner_gated=inputs)[0]
    assert view.available is True
    assert view.payload["warehouse_total_current_mr"] == 105
    assert view.payload["ownership_current_mr"] == 10.5


def test_owner_gated_input_present_but_block_absent_is_unavailable(session):
    inputs = OwnerGatedInputs(provenance="demo")
    views = build_analysis_views(
        session, _year(session), keys=("rollforward", "ppe"), owner_gated=inputs
    )
    assert [v.available for v in views] == [False, False]


def test_unknown_owner_gated_key_is_rejected(session):
    """The fall-through guards against a key added to the tuple but not handled."""
    from aram_backend.services.analysis_view import _owner_gated_view

    inputs = OwnerGatedInputs(provenance="demo", risk={"maturity_rows": (), "credit_rows": ()})
    with pytest.raises(AnalysisViewError, match="unknown owner-gated key"):
        _owner_gated_view(session, _year(session), "mystery", inputs, "")


def test_analysis_endpoint_demo_supplies_labelled_fixtures(api_client):
    """demo=true loads the shipped TEST/DEMO fixtures and labels their provenance."""
    from aram_backend.database import get_session

    generator = api_client.app.dependency_overrides[get_session]()
    session = next(generator)
    try:
        year_id = _year(session)
        session.commit()
    finally:
        generator.close()
    resp = api_client.get(f"/api/v1/years/{year_id}/analysis?keys=risk,disclosure,ppe&demo=true")
    assert resp.status_code == 200, resp.text
    views = {v["key"]: v for v in resp.json()["views"]}
    assert views["risk"]["available"] is True
    assert views["risk"]["payload"]["provenance"] == "demo"
    assert views["risk"]["payload"]["liquidity_total_mr"] > 0


def test_analysis_endpoint_is_honest_without_demo(api_client):
    """The default never fabricates an owner-gated note."""
    from aram_backend.database import get_session

    generator = api_client.app.dependency_overrides[get_session]()
    session = next(generator)
    try:
        year_id = _year(session)
        session.commit()
    finally:
        generator.close()
    resp = api_client.get(f"/api/v1/years/{year_id}/analysis?keys=risk,disclosure,ppe")
    views = {v["key"]: v for v in resp.json()["views"]}
    assert all(v["available"] is False for v in views.values())
