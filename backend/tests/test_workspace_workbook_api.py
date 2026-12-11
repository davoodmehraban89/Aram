"""Real HTTP workbook boundary, synthetic SQLite/PostgreSQL app data only."""

from datetime import UTC
from hashlib import sha256
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.config import Settings
from aram_backend.main import app
from aram_backend.models import User, WorkspaceCommand, WorkspaceHead
from conftest import make_user
from test_workspace_api import _engine
from test_workspace_api import draft_client as draft_client
from test_workspace_editing import _graph_year
from test_workspace_identity import identity_engine as identity_engine
from test_workspace_import import _additions, _database_snapshot, _wire


@pytest.fixture
def workbook_client(draft_client, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "aram_backend.workspace_workbook_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    return draft_client


def _upload(content, name="selected.xlsx"):
    return {
        "file": (name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    }


def test_download_preview_confirm_retry_and_reopen_real_http(workbook_client):
    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    initial = _database_snapshot(engine)
    for params in (
        {"kind": "blank"},
        {"kind": "current"},
        {"kind": "current", "include_ledger": "true"},
    ):
        download = client.get(url, params=params)
        assert download.status_code == 200, download.text
        assert ".xlsx" in download.headers["content-disposition"]
        assert (
            download.headers["content-type"]
            == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        book = load_workbook(BytesIO(download.content))
        assert book.sheetnames == ["Guide", "Period", "Ledger", "Notes", "Mappings", "FormulaRows"]
        book.close()
        preview = client.post(url + "/preview", files=_upload(download.content))
        assert preview.status_code == 200, preview.text
    assert _database_snapshot(engine) == initial
    content = _wire(engine, year, before, _additions())
    preview = client.post(url + "/preview", files=_upload(content))
    assert preview.status_code == 200, preview.text
    assert preview.json()["sha256"] == sha256(content).hexdigest()
    assert _database_snapshot(engine) == initial
    form = {
        "expected_sha256": preview.json()["sha256"],
        "request_key": "http-import",
        "actor": "forged-owner",
    }
    form["preview_id"] = preview.json()["preview_id"]
    confirmed = client.post(url + "/confirm", files=_upload(content), data=form)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["revision"] == 2
    assert confirmed.json()["retained_draft_only"]
    assert (
        client.post(url + "/confirm", files=_upload(content), data=form).json() == confirmed.json()
    )
    with Session(engine) as session:
        actor = session.scalar(
            select(WorkspaceCommand.actor).where(WorkspaceCommand.request_key == "http-import")
        )
        assert actor == str(session.scalar(select(User.id).where(User.username == "root")))
        assert session.get(WorkspaceHead, year).revision == 2
    with TestClient(app) as reopened:
        reopened.headers.update(client.headers)
        assert reopened.get(url).status_code == 200
        state = reopened.get(url).content
        assert reopened.post(url + "/preview", files=_upload(state)).status_code == 200
    # Different key cannot turn an old preview into fresh authorization.
    form["request_key"] = "stale-file"
    assert client.post(url + "/confirm", files=_upload(content), data=form).status_code == 409


def test_auth_nonwriter_bad_file_hash_scope_and_limits(workbook_client, monkeypatch):
    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    content = _wire(engine, year, before)
    with TestClient(app) as anonymous:
        assert anonymous.get(url).status_code == 401
        assert anonymous.post(url + "/preview", files=_upload(content)).status_code == 401
        assert (
            anonymous.post(
                url + "/confirm",
                files=_upload(content),
                data={"expected_sha256": "0" * 64, "request_key": "x", "preview_id": "0" * 64},
            ).status_code
            == 401
        )
    reviewer = make_user(client, "workbook-reviewer", "reviewer")
    reviewer_headers = {"Authorization": f"Bearer {reviewer}"}
    assert (
        client.post(url + "/preview", files=_upload(content), headers=reviewer_headers).status_code
        == 403
    )
    assert (
        client.post(
            url + "/confirm",
            files=_upload(content),
            data={"expected_sha256": "0" * 64, "request_key": "x", "preview_id": "0" * 64},
            headers=reviewer_headers,
        ).status_code
        == 403
    )
    initial = _database_snapshot(engine)
    authorization = client.post(url + "/preview", files=_upload(content)).json()["preview_id"]
    assert client.post(url + "/preview", files=_upload(content, "wrong.csv")).status_code == 422
    bad = client.post(url + "/preview", files=_upload(b"not a zip"))
    assert bad.status_code == 422
    assert bad.json()["errors"][0]["message_fa"]
    assert (
        client.post(
            url + "/confirm",
            files=_upload(content),
            data={
                "expected_sha256": "0" * 64,
                "request_key": "hash-mismatch",
                "preview_id": authorization,
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            url + "/confirm",
            files=_upload(content),
            data={"expected_sha256": "invalid", "request_key": "x"},
        ).status_code
        == 422
    )
    assert client.get("/api/v1/years/99999/draft/workbook").status_code == 404
    assert client.get(url, params={"kind": "synthetic"}).status_code == 409
    monkeypatch.setattr("aram_backend.workspace_workbook_api.MAX_BYTES", 16)
    assert client.post(url + "/preview", files=_upload(b"x" * 17)).status_code == 413
    assert _database_snapshot(engine) == initial


def test_http_late_failure_rolls_back_and_returns_no_internal_path(workbook_client):
    from sqlalchemy import event

    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    content = _wire(engine, year, before, _additions())
    form = {
        "expected_sha256": sha256(content).hexdigest(),
        "request_key": "late-failure",
        "preview_id": client.post(url + "/preview", files=_upload(content)).json()["preview_id"],
    }
    initial = _database_snapshot(engine)

    def fail(conn, cursor, statement, parameters, context, executemany):
        if statement.lower().startswith("insert into workspace_commands"):
            raise RuntimeError("/private/synthetic/path late failure")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        with TestClient(app, raise_server_exceptions=False) as failing:
            failing.headers.update(client.headers)
            response = failing.post(url + "/confirm", files=_upload(content), data=form)
        assert response.status_code == 500
        assert "/private" not in response.text
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert _database_snapshot(engine) == initial
    assert client.post(url + "/confirm", files=_upload(content), data=form).status_code == 200


def test_preparer_allowed_expired_session_and_store_failure(workbook_client, monkeypatch):
    from datetime import datetime, timedelta

    from aram_backend.models import AuthSession
    from aram_backend.services.source_store import SourceStoreError

    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    content = _wire(engine, year, before)
    token = make_user(client, "workbook-preparer", "preparer")
    headers = {"Authorization": f"Bearer {token}"}
    preview = client.post(url + "/preview", files=_upload(content), headers=headers)
    assert preview.status_code == 200
    initial = _database_snapshot(engine)

    def broken_store(self, content):
        raise SourceStoreError("/private/source/path")

    monkeypatch.setattr("aram_backend.services.source_store.SourceStore.put", broken_store)
    failure = client.post(
        url + "/confirm",
        files=_upload(content),
        headers=headers,
        data={
            "expected_sha256": sha256(content).hexdigest(),
            "request_key": "storage-fail",
            "preview_id": preview.json()["preview_id"],
        },
    )
    assert failure.status_code == 503
    assert "/private" not in failure.text
    assert _database_snapshot(engine) == initial
    with Session(engine) as session:
        user_id = session.scalar(select(User.id).where(User.username == "workbook-preparer"))
        for auth in session.scalars(select(AuthSession).where(AuthSession.user_id == user_id)):
            auth.expires_at = datetime.now(UTC) - timedelta(days=1)
        session.commit()
    assert client.get(url, headers=headers).status_code == 401
    assert client.post(url + "/preview", files=_upload(content), headers=headers).status_code == 401


def test_actual_empty_period_capture_sample_import_and_retained_evaluation(workbook_client):
    from aram_backend.models import Company, FiscalYear, WorkspaceRevision

    client = workbook_client
    engine = _engine()
    with Session(engine) as session:
        company = Company(code="SYNTHETIC-EMPTY-HTTP", name="Synthetic empty HTTP")
        session.add(company)
        session.flush()
        year = FiscalYear(company_id=company.id, year=1404)
        session.add(year)
        session.commit()
        year_id = year.id
    base = f"/api/v1/years/{year_id}/draft"
    url = base + "/workbook"
    assert client.get(url).status_code == 409  # GET must never silently capture
    assert client.post(base + "/capture", json={}).status_code == 200
    sample = client.get(url, params={"kind": "synthetic"})
    assert sample.status_code == 200, sample.text
    preview = client.post(url + "/preview", files=_upload(sample.content))
    assert preview.status_code == 200, preview.text
    confirmed = client.post(
        url + "/confirm",
        files=_upload(sample.content),
        data={
            "expected_sha256": preview.json()["sha256"],
            "request_key": "sample",
            "preview_id": preview.json()["preview_id"],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    with Session(engine) as session:
        import json

        payload = json.loads(session.get(WorkspaceRevision, (year_id, 2)).document)["workbook"]
        note_id = payload["notes"][0]["id"]
    evaluation = client.get(base + f"/evaluate/{note_id}", params={"revision": 2})
    assert evaluation.status_code == 200, evaluation.text
    assert evaluation.json()["rows"][0]["value"] == "1"
    assert client.get(url, params={"kind": "synthetic"}).status_code == 409


def test_uploaded_basename_is_retained_for_lineage_and_replay(workbook_client):
    from aram_backend.models import SourceDocument

    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    content = _wire(engine, year, before)
    data = {
        "expected_sha256": sha256(content).hexdigest(),
        "request_key": "lineage-name",
        "preview_id": client.post(url + "/preview", files=_upload(content)).json()["preview_id"],
    }
    result = client.post(
        url + "/confirm", files=_upload(content, "downloaded-current.xlsx"), data=data
    )
    assert result.status_code == 200, result.text
    with Session(engine) as session:
        source = session.scalar(
            select(SourceDocument).where(
                SourceDocument.year_id == year,
                SourceDocument.file_hash == sha256(content).hexdigest(),
            )
        )
        assert source.filename == "downloaded-current.xlsx"
    repeated = client.post(
        url + "/confirm", files=_upload(content, "renamed-retry.xlsx"), data=data
    )
    assert repeated.json() == result.json()


def test_confirm_requires_server_preview_not_client_hash(workbook_client):
    client = workbook_client
    year, _, before = _graph_year(_engine())
    content = _wire(_engine(), year, before)
    response = client.post(
        f"/api/v1/years/{year}/draft/workbook/confirm",
        files=_upload(content),
        data={"expected_sha256": sha256(content).hexdigest(), "request_key": "no-preview"},
    )
    assert response.status_code == 422


def test_preview_reports_exact_before_after_changes(workbook_client):
    client = workbook_client
    year, _, before = _graph_year(_engine())
    content = _wire(_engine(), year, before, _additions())
    result = client.post(f"/api/v1/years/{year}/draft/workbook/preview", files=_upload(content))
    assert result.status_code == 200
    assert result.json()["preview_id"]
    assert result.json()["changes"]["notes"]
    assert result.json()["changes"]["formula_rows"]


def test_preview_authorization_scope_tamper_and_persistent_replay(workbook_client):
    from aram_backend.services.workspace_identity import reconstruct

    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    content = _wire(engine, year, before, _additions())
    preview = client.post(url + "/preview", files=_upload(content)).json()
    form = dict(
        expected_sha256=sha256(content).hexdigest(),
        request_key="authorized",
        preview_id=preview["preview_id"],
    )
    initial = _database_snapshot(engine)
    wrong = dict(form, preview_id="0" * 64)
    assert client.post(url + "/confirm", files=_upload(content), data=wrong).status_code == 409
    other = make_user(client, "other-preparer", "preparer")
    # Adding a user legitimately changes auth tables, but never workspace state.
    assert (
        client.post(
            url + "/confirm",
            files=_upload(content),
            data=form,
            headers={"Authorization": f"Bearer {other}"},
        ).status_code
        == 409
    )
    changed = _wire(engine, year, before)
    assert (
        client.post(
            url + "/confirm",
            files=_upload(changed),
            data=dict(form, expected_sha256=sha256(changed).hexdigest()),
        ).status_code
        == 409
    )
    assert _database_snapshot(engine)["workspace_heads"] == initial["workspace_heads"]
    first = client.post(url + "/confirm", files=_upload(content), data=form)
    assert first.status_code == 200, first.text
    with Session(engine) as session:
        receipt = reconstruct(session, year, 2)
    next_content = _wire(engine, year, receipt)
    next_preview = client.post(url + "/preview", files=_upload(next_content)).json()
    assert (
        client.post(
            url + "/confirm",
            files=_upload(next_content),
            data=dict(
                expected_sha256=sha256(next_content).hexdigest(),
                request_key="next-authorized",
                preview_id=next_preview["preview_id"],
            ),
        ).status_code
        == 200
    )
    # New app client, same persisted key; replay survives later head and lost response.
    with TestClient(app) as reopened:
        reopened.headers.update(client.headers)
        repeated = reopened.post(url + "/confirm", files=_upload(content), data=form)
    assert repeated.json() == first.json()
    assert (
        client.post(
            url + "/confirm",
            files=_upload(content),
            data=dict(form, request_key="new-key-old-preview"),
        ).status_code
        == 409
    )


def test_actual_preview_delete_move_mapping_and_formula_retarget(workbook_client):
    from aram_backend.models import FiscalYear
    from aram_backend.services.workspace_import import read_import_snapshot

    client = workbook_client
    engine = _engine()
    year, _, before = _graph_year(engine)
    url = f"/api/v1/years/{year}/draft/workbook"
    with Session(engine) as session:
        snapshot = read_import_snapshot(
            session,
            company_id=session.get(FiscalYear, year).company_id,
            year_id=year,
            revision=1,
            digest=before["digest"],
        )
    by_number = {n.number: n for n in snapshot.notes}
    row = next(r for r in snapshot.rows if r.note == by_number["10"].id)
    sheets = _additions()
    sheets["Notes"].extend(
        [
            dict(op="delete", note_id=by_number["1"].id, expected_revision="1"),
            dict(op="update", note_id=by_number["2"].id, expected_revision="1", position="0"),
        ]
    )
    sheets["FormulaRows"].append(
        dict(
            op="update",
            row_id=row.id,
            note_id=row.note,
            expected_revision="1",
            row_order="0",
            label=row.label,
            formula_logic='note("11",0)+5',
        )
    )
    result = client.post(url + "/preview", files=_upload(_wire(engine, year, before, sheets)))
    assert result.status_code == 200, result.text
    effects = result.json()["changes"]
    notes = {e["id"]: e for e in effects["notes"]}
    assert notes[by_number["1"].id]["operation"] == "delete"
    assert notes[by_number["1"].id]["after"] is None
    assert (
        notes[by_number["2"].id]["before"]["position"]
        != notes[by_number["2"].id]["after"]["position"]
    )
    formula = next(e for e in effects["formula_rows"] if e["id"] == row.id)
    assert formula["before"]["binding"]["calls"][0]["target"]["note"] == by_number["8"].id
    assert formula["after"]["binding"]["calls"][0]["target"]["note"] == "temp:new"
    assert effects["mappings"][0]["after"]["note"] == "temp:new"
