"""Independent fresh-checkout T1 for legacy statement API authorization.

Creates a temporary SQLite-backed application with real authenticated sessions,
then independently verifies reviewer read/approval access, denial on all 16
legacy mutation routes, unchanged read snapshots, and preparer write access.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from aram_backend.config import Settings
from aram_backend.database import Base, build_engine, ensure_triggers, get_session
from aram_backend.main import app

CREDENTIAL = "fixture-auth-value"


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _create_user(
    client: TestClient, admin_headers: dict[str, str], username: str, role: str
) -> dict[str, str]:
    response = client.post(
        "/api/v1/users",
        json={"username": username, "password": CREDENTIAL, "role": role},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    return _login(client, username, CREDENTIAL)


def _run() -> None:
    with tempfile.TemporaryDirectory(prefix="aram-auth-t1-") as directory:
        root = Path(directory)
        engine = build_engine(f"sqlite:///{root / 'auth-t1.sqlite'}")
        Base.metadata.create_all(engine)
        ensure_triggers(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        def override_session():
            with factory() as session:
                yield session

        app.dependency_overrides[get_session] = override_session
        settings = Settings(source_store_root=str(root / "store"))
        try:
            with (
                patch("aram_backend.statement_api.get_settings", return_value=settings),
                patch("aram_backend.admin_api.get_settings", return_value=settings),
                TestClient(app) as client,
            ):
                bootstrap = client.post(
                    "/api/v1/users",
                    json={"username": "t1-root", "password": CREDENTIAL},
                )
                assert bootstrap.status_code == 200, bootstrap.text
                admin = _login(client, "t1-root", CREDENTIAL)

                company = client.post(
                    "/api/v1/companies",
                    json={"code": "T1-RBAC", "name": "Authorization T1", "year": 1404},
                    headers=admin,
                )
                assert company.status_code == 200, company.text
                company_id = company.json()["company_id"]
                year_id = company.json()["year_id"]
                year = f"/api/v1/years/{year_id}"

                note_payload = {
                    "note_number": "1",
                    "title": "Synthetic note",
                    "statement": "BS",
                    "section": "assets",
                }
                note_response = client.post(
                    f"{year}/notes", json=note_payload, headers=admin
                )
                assert note_response.status_code == 200, note_response.text
                note_id = note_response.json()["note_id"]

                mapping_response = client.post(
                    f"{year}/mappings",
                    json={"account_code": "001", "target_note_id": note_id},
                    headers=admin,
                )
                assert mapping_response.status_code == 200, mapping_response.text
                mapping_id = mapping_response.json()["mapping_id"]

                row_response = client.post(
                    f"{year}/notes/{note_id}/rows",
                    json={"row_order": 1, "label": "Synthetic row"},
                    headers=admin,
                )
                assert row_response.status_code == 200, row_response.text
                row_id = row_response.json()["row_id"]

                reviewer = _create_user(client, admin, "t1-reviewer", "reviewer")
                preparer = _create_user(client, admin, "t1-preparer", "preparer")

                read_paths = (
                    "/api/v1/periods",
                    f"{year}/notes",
                    f"{year}/mappings",
                    f"/api/v1/notes/{note_id}/rows",
                    f"{year}/statements",
                )
                for path in read_paths:
                    response = client.get(path, headers=reviewer)
                    assert response.status_code == 200, (path, response.text)

                approval = client.post(f"{year}/approve", headers=reviewer)
                assert approval.status_code != 403, approval.text
                if approval.status_code == 200:
                    assert approval.json().get("approved") is False
                else:
                    assert approval.status_code == 422, approval.text
                preparer_approval = client.post(f"{year}/approve", headers=preparer)
                assert preparer_approval.status_code == 403, preparer_approval.text

                before = {}
                for path in read_paths:
                    response = client.get(path, headers=reviewer)
                    assert response.status_code == 200, (path, response.text)
                    before[path] = response.json()

                workbook = {
                    "files": {
                        "file": (
                            "synthetic.xlsx",
                            b"not a workbook",
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    }
                }
                attempts = (
                    (
                        "POST",
                        "/api/v1/companies",
                        {"json": {"code": "T1-NEW", "name": "New", "year": 1404}},
                    ),
                    (
                        "POST",
                        f"/api/v1/companies/{company_id}/years",
                        {"json": {"year": 1405}},
                    ),
                    ("POST", f"{year}/ledger", workbook),
                    (
                        "POST",
                        f"{year}/notes",
                        {"json": {**note_payload, "note_number": "2"}},
                    ),
                    (
                        "POST",
                        f"{year}/mappings",
                        {"json": {"account_code": "002", "target_note_id": note_id}},
                    ),
                    ("POST", f"{year}/statements/build", {}),
                    ("POST", f"{year}/mappings/import-strict", workbook),
                    ("POST", f"{year}/mappings/import", workbook),
                    (
                        "POST",
                        f"{year}/mappings/carry-forward",
                        {"json": {"from_year_id": year_id}},
                    ),
                    (
                        "POST",
                        f"{year}/notes/{note_id}/rows",
                        {"json": {"row_order": 2, "label": "New row"}},
                    ),
                    (
                        "PUT",
                        f"{year}/notes/{note_id}",
                        {"json": {"title": "Changed"}},
                    ),
                    (
                        "PUT",
                        f"{year}/mappings/{mapping_id}",
                        {"json": {"mapping_type": "closing"}},
                    ),
                    (
                        "PUT",
                        f"{year}/notes/{note_id}/rows/{row_id}",
                        {"json": {"label": "Changed"}},
                    ),
                    ("DELETE", f"{year}/notes/{note_id}/rows/{row_id}", {}),
                    ("DELETE", f"{year}/mappings/{mapping_id}", {}),
                    ("DELETE", f"{year}/notes/{note_id}", {}),
                )
                assert len(attempts) == 16
                failures = []
                for method, path, kwargs in attempts:
                    response = client.request(
                        method, path, headers=reviewer, **kwargs
                    )
                    if response.status_code != 403:
                        failures.append((method, path, response.status_code))
                assert not failures, failures

                for path, snapshot in before.items():
                    response = client.get(path, headers=reviewer)
                    assert response.status_code == 200, (path, response.text)
                    assert response.json() == snapshot, path

                preparer_company = client.post(
                    "/api/v1/companies",
                    json={
                        "code": "T1-PREPARER",
                        "name": "Preparer write T1",
                        "year": 1404,
                    },
                    headers=preparer,
                )
                assert preparer_company.status_code == 200, preparer_company.text
                preparer_company_id = preparer_company.json()["company_id"]
                preparer_year_id = preparer_company.json()["year_id"]
                next_year = client.post(
                    f"/api/v1/companies/{preparer_company_id}/years",
                    json={"year": 1405},
                    headers=preparer,
                )
                assert next_year.status_code == 200, next_year.text
                preparer_note = client.post(
                    f"/api/v1/years/{preparer_year_id}/notes",
                    json=note_payload,
                    headers=preparer,
                )
                assert preparer_note.status_code == 200, preparer_note.text

                print(
                    "PASS: independent authorization T1; reviewer reads and approval "
                    "access preserved; all 16 legacy writes return 403 without state "
                    "change; preparer company/year/note writes succeed; preparer "
                    "approval remains forbidden"
                )
        finally:
            app.dependency_overrides.clear()
            Base.metadata.drop_all(engine)
            engine.dispose()


def main() -> None:
    _run()


if __name__ == "__main__":
    main()
