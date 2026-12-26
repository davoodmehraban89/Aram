"""Real-session role regressions for legacy financial write routes."""

from conftest import make_user

CSV = (
    "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
    "8348,14,نقد,1404,O,,,,,0,100,0,100\n"
).encode()


def test_reviewer_cannot_modify_legacy_financial_routes(api_client):
    c = api_client
    company = c.post(
        "/api/v1/companies", json={"code": "ROLE-BASE", "name": "نمونه", "year": 1404}
    )
    assert company.status_code == 200
    company_id = company.json()["company_id"]
    year_id = company.json()["year_id"]
    year = f"/api/v1/years/{year_id}"
    note = c.post(
        f"{year}/notes",
        json={"note_number": "6", "title": "نقد", "statement": "BS", "section": "Assets"},
    )
    assert note.status_code == 200
    note_id = note.json()["note_id"]
    mapping = c.post(
        f"{year}/mappings", json={"account_code": "148348", "target_note_id": note_id}
    )
    assert mapping.status_code == 200
    mapping_id = mapping.json()["mapping_id"]
    row = c.post(f"{year}/notes/{note_id}/rows", json={"row_order": 0, "label": "نمونه"})
    assert row.status_code == 200
    row_id = row.json()["row_id"]

    token = make_user(c, "reviewonly", "reviewer")
    headers = {"Authorization": f"Bearer {token}"}
    read_paths = [
        "/api/v1/periods",
        f"{year}/notes",
        f"{year}/mappings",
        f"/api/v1/notes/{note_id}/rows",
        f"{year}/statements",
    ]
    snapshots = {}
    for path in read_paths:
        response = c.get(path, headers=headers)
        assert response.status_code == 200, path
        snapshots[path] = response.json()

    upload = {"files": {"file": ("ledger.csv", CSV, "text/csv")}}
    workbook = {"files": {"file": ("mapping.xlsx", b"invalid synthetic workbook", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}}
    requests = [
        ("POST", "/api/v1/companies", {"json": {"code": "DENIED", "name": "نمونه", "year": 1404}}),
        ("POST", f"/api/v1/companies/{company_id}/years", {"json": {"year": 1405}}),
        ("POST", f"{year}/ledger", upload),
        ("POST", f"{year}/notes", {"json": {"note_number": "7", "title": "نمونه", "statement": "BS", "section": "Assets"}}),
        ("POST", f"{year}/mappings", {"json": {"account_code": "123456", "target_note_id": note_id}}),
        ("POST", f"{year}/statements/build", {}),
        ("POST", f"{year}/mappings/import-strict", workbook),
        ("POST", f"{year}/mappings/import", workbook),
        ("POST", f"{year}/mappings/carry-forward", {"json": {"from_year_id": year_id}}),
        ("POST", f"{year}/notes/{note_id}/rows", {"json": {"row_order": 1, "label": "رد"}}),
        ("PUT", f"{year}/notes/{note_id}", {"json": {"title": "رد"}}),
        ("DELETE", f"{year}/notes/{note_id}", {}),
        ("PUT", f"{year}/mappings/{mapping_id}", {"json": {"mapping_type": "closing"}}),
        ("DELETE", f"{year}/mappings/{mapping_id}", {}),
        ("PUT", f"{year}/notes/{note_id}/rows/{row_id}", {"json": {"label": "رد"}}),
        ("DELETE", f"{year}/notes/{note_id}/rows/{row_id}", {}),
    ]
    for method, path, kwargs in requests:
        response = c.request(method, path, headers=headers, **kwargs)
        assert response.status_code == 403, (method, path, response.status_code, response.text)

    for path, before in snapshots.items():
        response = c.get(path, headers=headers)
        assert response.status_code == 200
        assert response.json() == before, path


def test_preparer_can_create_import_map_and_build(api_client):
    c = api_client
    token = make_user(c, "statementprep", "preparer")
    headers = {"Authorization": f"Bearer {token}"}
    response = c.post(
        "/api/v1/companies",
        json={"code": "ROLE-PREP", "name": "نمونه", "year": 1404},
        headers=headers,
    )
    assert response.status_code == 200
    year = f"/api/v1/years/{response.json()['year_id']}"
    response = c.post(
        f"{year}/ledger",
        files={"file": ("ledger.csv", CSV, "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    response = c.post(
        f"{year}/notes",
        json={"note_number": "6", "title": "نقد", "statement": "BS", "section": "Assets"},
        headers=headers,
    )
    assert response.status_code == 200
    response = c.post(
        f"{year}/mappings",
        json={"account_code": "148348", "target_note_id": response.json()["note_id"]},
        headers=headers,
    )
    assert response.status_code == 200
    response = c.post(f"{year}/statements/build", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["unmapped_accounts"] == []
    assert c.post(f"{year}/approve", headers=headers).status_code == 403
