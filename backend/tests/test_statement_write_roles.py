"""Audit remediation: legacy statement writes require preparer or admin."""

from conftest import make_user


def test_reviewer_cannot_mutate_legacy_statement_routes(api_client):
    # Real authenticated sessions and the normal isolated SQLite API fixture.
    root = "/api/v1"
    company = api_client.post(
        f"{root}/companies", json={"code": "SYN", "name": "Synthetic", "year": 1404}
    )
    assert company.status_code == 200, company.text
    company_id, year_id = company.json()["company_id"], company.json()["year_id"]
    year = f"{root}/years/{year_id}"
    note = {"note_number": "1", "title": "Synthetic note", "statement": "BS", "section": "assets"}
    response = api_client.post(f"{year}/notes", json=note)
    assert response.status_code == 200, response.text
    note_id = response.json()["note_id"]
    mapping = api_client.post(
        f"{year}/mappings", json={"account_code": "001", "target_note_id": note_id}
    )
    assert mapping.status_code == 200, mapping.text
    mapping_id = mapping.json()["mapping_id"]
    row = api_client.post(f"{year}/notes/{note_id}/rows", json={"row_order": 1, "label": "Synthetic"})
    assert row.status_code == 200, row.text
    row_id = row.json()["row_id"]
    token = make_user(api_client, "write-reviewer", "reviewer")
    headers = {"Authorization": f"Bearer {token}"}
    read_paths = [
        f"{root}/periods",
        f"{year}/notes",
        f"{year}/mappings",
        f"{root}/notes/{note_id}/rows",
        f"{year}/statements",
    ]
    snapshots = {}
    for path in read_paths:
        response = api_client.get(path, headers=headers)
        assert response.status_code == 200, response.text
        snapshots[path] = response.json()

    workbook = {"files": {"file": ("synthetic.xlsx", b"not a workbook")}}
    attempts = [
        ("POST", f"{root}/companies", {"json": {"code": "NEW", "name": "New", "year": 1404}}),
        ("POST", f"{root}/companies/{company_id}/years", {"json": {"year": 1405}}),
        ("POST", f"{year}/ledger", workbook),
        ("POST", f"{year}/notes", {"json": {**note, "note_number": "2"}}),
        ("POST", f"{year}/mappings", {"json": {"account_code": "002", "target_note_id": note_id}}),
        ("POST", f"{year}/statements/build", {}),
        ("POST", f"{year}/mappings/import-strict", workbook),
        ("POST", f"{year}/mappings/import", workbook),
        ("POST", f"{year}/mappings/carry-forward", {"json": {"from_year_id": year_id}}),
        ("POST", f"{year}/notes/{note_id}/rows", {"json": {"row_order": 2, "label": "New"}}),
        ("PUT", f"{year}/notes/{note_id}", {"json": {"title": "Changed"}}),
        ("PUT", f"{year}/mappings/{mapping_id}", {"json": {"mapping_type": "closing"}}),
        ("PUT", f"{year}/notes/{note_id}/rows/{row_id}", {"json": {"label": "Changed"}}),
        ("DELETE", f"{year}/notes/{note_id}/rows/{row_id}", {}),
        ("DELETE", f"{year}/mappings/{mapping_id}", {}),
        ("DELETE", f"{year}/notes/{note_id}", {}),
    ]
    failures = []
    for method, path, kwargs in attempts:
        response = api_client.request(method, path, headers=headers, **kwargs)
        if response.status_code != 403:
            failures.append((method, path, response.status_code))
    assert not failures, failures
    for path, before in snapshots.items():
        response = api_client.get(path, headers=headers)
        assert response.status_code == 200, response.text
        assert response.json() == before


def test_preparer_can_create_company_year_and_note(api_client):
    token = make_user(api_client, "write-preparer", "preparer")
    headers = {"Authorization": f"Bearer {token}"}
    response = api_client.post(
        "/api/v1/companies",
        json={"code": "SYN", "name": "Synthetic", "year": 1404},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    company_id, year_id = response.json()["company_id"], response.json()["year_id"]
    response = api_client.post(
        f"/api/v1/companies/{company_id}/years", json={"year": 1405}, headers=headers
    )
    assert response.status_code == 200, response.text
    response = api_client.post(
        f"/api/v1/years/{year_id}/notes",
        json={"note_number": "1", "title": "Synthetic note", "statement": "BS", "section": "assets"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert api_client.get(f"/api/v1/years/{year_id}/notes", headers=headers).status_code == 200
