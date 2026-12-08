from pathlib import Path

from sqlalchemy import select

from aram_backend.models import Company, FinancialStatement
from aram_backend.services.desktop_demo import seed_demo
from aram_backend.services.statement_build import build_statements, drill_down


def test_trial_seed_build_and_idempotence(session, tmp_path):
    fixture = Path(__file__).resolve().parents[2] / "packs/demo/desktop_trial.json"
    seed_demo(session, fixture, tmp_path / "store")
    session.commit()
    seed_demo(session, fixture, tmp_path / "store")
    session.commit()
    companies = list(session.scalars(select(Company)))
    assert len(companies) == 1
    year = companies[0].fiscal_years[0]
    result = build_statements(session, year.id)
    session.commit()
    assert {statement.statement_type.value for statement in result.statements} == {"BS", "IS"}
    totals = {
        statement.statement_type.value: [line.mapped_total for line in statement.lines]
        for statement in result.statements
    }
    assert totals["BS"] == [100000000, 100000000]
    assert sum(totals["IS"]) == 0
    assert drill_down(session, result.statements[0].lines[0].id)["accounts"]
    assert len(list(session.scalars(select(FinancialStatement)))) == 2


def test_saved_periods_authenticated(api_client):
    created = api_client.post(
        "/api/v1/companies", json={"code": "saved", "name": "Synthetic", "year": 1404}
    ).json()
    periods = api_client.get("/api/v1/periods").json()["periods"]
    assert periods[0]["year_id"] == created["year_id"]
    assert periods[0]["company_name"] == "Synthetic"
