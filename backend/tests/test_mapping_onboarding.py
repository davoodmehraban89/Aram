from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from aram_backend.models import FiscalYear, MappingRule, NoteDefinition
from aram_backend.services.mapping_onboarding import mapping_workbook, preview_mappings


def setup_period(client):
    year = client.post(
        "/api/v1/companies", json={"code": "map-test", "name": "Synthetic onboarding", "year": 1404}
    ).json()["year_id"]
    sample = client.get(f"/api/v1/years/{year}/ledger-template?sample=true").content
    assert (
        client.post(
            f"/api/v1/years/{year}/ledger",
            files={"file": ("ledger.xlsx", sample)},
            data={"strict": "true"},
        ).status_code
        == 200
    )
    return year


def edit(content, callback):
    wb = load_workbook(BytesIO(content))
    callback(wb)
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_download_preview_import_sample_compatible_with_ledger_and_replay(api_client):
    year = setup_period(api_client)
    content = api_client.get(f"/api/v1/years/{year}/mapping-template?sample=true").content
    wb = load_workbook(BytesIO(content))
    assert wb.sheetnames == ["Mappings", "Guide", "Period"]
    assert len(list(wb["Guide"].values)) > 7
    wb.close()
    result = api_client.post(
        f"/api/v1/years/{year}/mappings/preview", files={"file": ("sample.xlsx", content)}
    )
    assert result.json()["can_import"] and result.json()["count"] == 4
    assert "_all_rows" not in result.json()
    assert api_client.get(f"/api/v1/years/{year}/notes").json()["notes"] == []
    result = api_client.post(
        f"/api/v1/years/{year}/mappings/import-strict", files={"file": ("sample.xlsx", content)}
    )
    assert result.status_code == 200 and result.json()["created"] == 4
    assert api_client.get(f"/api/v1/years/{year}/unknown-accounts").json()["count"] == 0
    assert api_client.get(f"/api/v1/years/{year}/notes").json()["notes"][0]["title"] != "1"
    assert (
        api_client.post(
            f"/api/v1/years/{year}/mappings/import-strict", files={"file": ("sample.xlsx", content)}
        ).json()["created"]
        == 0
    )
    assert api_client.post(f"/api/v1/years/{year}/statements/build").status_code == 200


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown",
        "wrong_period",
        "formula",
        "duplicate",
        "statement",
        "type",
        "empty_number",
        "conflict",
        "headers",
        "garbage",
        "blank",
        "metadata",
    ],
)
def test_invalid_file_leaves_no_partial_notes_or_mappings(api_client, mutation):
    year = setup_period(api_client)
    content = api_client.get(f"/api/v1/years/{year}/mapping-template?sample=true").content

    def change(wb):
        ws = wb["Mappings"]
        if mutation == "unknown":
            ws.cell(3, 1).value = "does-not-exist"
        elif mutation == "wrong_period":
            wb["Period"].cell(2, 2).value = 1403
        elif mutation == "formula":
            ws.cell(3, 3).value = "=1+1"
        elif mutation == "duplicate":
            ws.cell(3, 1).value = ws.cell(2, 1).value
        elif mutation == "statement":
            ws.cell(3, 4).value = "INVALID"
        elif mutation == "type":
            ws.cell(3, 6).value = "INVALID"
        elif mutation == "empty_number":
            ws.cell(3, 3).value = None
        elif mutation == "headers":
            ws.cell(1, 2).value = ws.cell(1, 1).value
        elif mutation == "metadata":
            ws.cell(3, 3).value = ws.cell(2, 3).value

    if mutation == "garbage":
        content = b"not xlsx"
    elif mutation == "blank":
        content = api_client.get(f"/api/v1/years/{year}/mapping-template").content
    else:
        content = edit(content, change)
    if mutation == "conflict":
        note = api_client.post(
            f"/api/v1/years/{year}/notes",
            json={"note_number": "2", "title": "Different", "statement": "BS", "section": "Other"},
        ).json()
        assert note["note_id"]
    before = api_client.get(f"/api/v1/years/{year}/notes").json()
    preview = api_client.post(
        f"/api/v1/years/{year}/mappings/preview", files={"file": ("bad.xlsx", content)}
    )
    assert preview.status_code == 422 or not preview.json()["can_import"]
    if preview.status_code == 200:
        assert {"sheet", "row", "column", "reason"} <= set(preview.json()["errors"][0])
    result = api_client.post(
        f"/api/v1/years/{year}/mappings/import-strict", files={"file": ("bad.xlsx", content)}
    )
    assert result.status_code == 422
    assert api_client.get(f"/api/v1/years/{year}/notes").json() == before
    assert api_client.get(f"/api/v1/years/{year}/unknown-accounts").json()["count"] == 4


def test_preview_service_does_not_write_and_rejects_existing_different_mapping(session):
    from test_mapping_workflow import _balanced_mapped

    year = _balanced_mapped(session)
    content = mapping_workbook(year, True)

    def counts():
        return (
            session.scalar(select(func.count(NoteDefinition.id))),
            session.scalar(select(func.count(MappingRule.id))),
        )

    before = counts()
    assert not preview_mappings(session, year, content)["can_import"]
    assert counts() == before
    empty = mapping_workbook(session.get(FiscalYear, year.id), False)
    assert not preview_mappings(session, year, empty)["can_import"]


def test_late_apply_error_rolls_back_notes_and_mappings(api_client, monkeypatch):
    from aram_backend.services import mapping_onboarding

    year = setup_period(api_client)
    content = api_client.get(f"/api/v1/years/{year}/mapping-template?sample=true").content
    original = mapping_onboarding.import_mappings_strict

    def fail_after_flush(db, fiscal_year, data):
        original(db, fiscal_year, data)
        raise ValueError("injected failure after all inserts flushed")

    monkeypatch.setattr(mapping_onboarding, "import_mappings_strict", fail_after_flush)
    response = api_client.post(
        f"/api/v1/years/{year}/mappings/import-strict", files={"file": ("sample.xlsx", content)}
    )
    assert response.status_code == 422
    assert api_client.get(f"/api/v1/years/{year}/notes").json()["notes"] == []
    assert api_client.get(f"/api/v1/years/{year}/unknown-accounts").json()["count"] == 4


def test_conflicting_existing_mapping_refused_without_implicit_retarget(api_client):
    year = setup_period(api_client)
    note = api_client.post(
        f"/api/v1/years/{year}/notes",
        json={
            "note_number": "99",
            "title": "Existing synthetic",
            "statement": "BS",
            "section": "Assets",
        },
    ).json()
    api_client.post(
        f"/api/v1/years/{year}/mappings",
        json={"account_code": "111101", "target_note_id": note["note_id"]},
    )
    content = api_client.get(f"/api/v1/years/{year}/mapping-template?sample=true").content
    result = api_client.post(
        f"/api/v1/years/{year}/mappings/preview", files={"file": ("sample.xlsx", content)}
    ).json()
    assert not result["can_import"]
    assert any(error["column"] == "target_note_number" for error in result["errors"])
    assert (
        api_client.post(
            f"/api/v1/years/{year}/mappings/import-strict", files={"file": ("sample.xlsx", content)}
        ).status_code
        == 422
    )
    assert len(api_client.get(f"/api/v1/years/{year}/notes").json()["notes"]) == 1
