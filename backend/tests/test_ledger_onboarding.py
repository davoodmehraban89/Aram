from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import func, select

from aram_backend.database import get_session
from aram_backend.main import app
from aram_backend.models import LedgerBalance, SourceDocument
from aram_backend.services.ledger_onboarding import ledger_workbook, preview_ledger


def test_sample_is_real_parser_ready_workbook_and_blank_has_no_data():
    result = preview_ledger(ledger_workbook(1404, True), "sample.xlsx", 1404)
    assert result["can_import"] and result["rows_for_year"] == 4
    assert not preview_ledger(ledger_workbook(1404, False), "blank.xlsx", 1404)["can_import"]
    assert not preview_ledger(ledger_workbook(1403, True), "wrong-year.xlsx", 1404)["can_import"]


def test_preview_is_read_only_and_strict_rejects_entire_invalid_file(api_client):
    year = api_client.post(
        "/api/v1/companies", json={"code": "empty", "name": "Synthetic", "year": 1404}
    ).json()["year_id"]
    response = api_client.get(f"/api/v1/years/{year}/ledger-template?sample=true")
    assert response.status_code == 200
    good = response.content
    preview = api_client.post(
        f"/api/v1/years/{year}/ledger-preview", files={"file": ("sample.xlsx", good)}
    )
    assert preview.json()["rows_for_year"] == 4
    wb = load_workbook(BytesIO(good))
    wb.active.cell(3, 13).value = "invalid-money"
    buffer = BytesIO()
    wb.save(buffer)
    wb.close()
    invalid = buffer.getvalue()
    result = api_client.post(
        f"/api/v1/years/{year}/ledger-preview", files={"file": ("bad.xlsx", invalid)}
    ).json()
    assert not result["can_import"] and result["errors"]
    refused = api_client.post(
        f"/api/v1/years/{year}/ledger",
        data={"strict": "true"},
        files={"file": ("bad.xlsx", invalid)},
    )
    assert refused.status_code == 422
    generator = app.dependency_overrides[get_session]()
    with next(generator) as db:
        assert db.scalar(select(func.count(LedgerBalance.id))) == 0
        assert db.scalar(select(func.count(SourceDocument.id))) == 0
    generator.close()
    assert (
        api_client.post(
            f"/api/v1/years/{year}/ledger",
            data={"strict": "true"},
            files={"file": ("sample.xlsx", good)},
        ).status_code
        == 200
    )
    queue = api_client.get(f"/api/v1/years/{year}/unknown-accounts").json()
    assert queue["count"] == 4
    assert {row["account_full_code"] for row in queue["accounts"]} == {
        "111101",
        "311101",
        "411101",
        "511101",
    }
