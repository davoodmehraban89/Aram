"""Authenticated normal-app draft contract; synthetic sources only."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.database import get_session
from aram_backend.main import app
from aram_backend.models import NoteDefinition, WorkspaceCommand, WorkspaceHead
from conftest import login, make_user
from test_workspace_editing import _graph_year
from test_workspace_identity import identity_engine as identity_engine


@pytest.fixture
def draft_client(identity_engine):
    def sessions():
        with Session(identity_engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = sessions
    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/v1/users",
                    json={
                        "username": "root",
                        "password": "supersecret",  # pragma: allowlist secret - synthetic fixture
                    },
                ).status_code
                == 200
            )
            login(client, "root", "supersecret")
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


def _engine():
    generator = app.dependency_overrides[get_session]()
    session = next(generator)
    engine = session.get_bind()
    generator.close()
    return engine


def _command(receipt, change, key="synthetic-retry"):
    return {
        "revision": receipt["revision"],
        "digest": receipt["digest"],
        "change": change,
        "request_key": key,
    }


def test_real_authenticated_draft_history_binding_retry_and_source_isolation(draft_client):
    engine = _engine()
    year, eight, _ = _graph_year(engine)
    base = f"/api/v1/years/{year}/draft"
    state = draft_client.get(base).json()
    ids = {n["number"]: n["id"] for n in state["graph"]["notes"]}
    derived_row = state["graph"]["dependencies"][0]
    change = {
        "operation": "insert",
        "position": 7,
        "title": "Synthetic inserted",
        "statement": "BS",
        "section": "Assets",
        "renumber": True,
    }
    command = _command(state, change)
    preview = draft_client.post(
        base + "/preview", json={k: v for k, v in command.items() if k != "request_key"}
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["affected_formula_rows"]
    applied = draft_client.post(base + "/apply", json=command)
    assert applied.status_code == 200, applied.text
    second = draft_client.get(base).json()
    assert next(n for n in second["graph"]["notes"] if n["id"] == ids["8"])["number"] == "9"
    assert second["graph"]["dependencies"][0] == derived_row
    # Reopen via new real HTTP client/session, same authenticated identity.
    with TestClient(app) as reopened:
        reopened.headers.update(draft_client.headers)
        history = reopened.get(base).json()
        assert [h["revision"] for h in history["history"]] == [2, 1]
        for revision in (1, 2):
            result = reopened.get(base + f"/evaluate/{ids['10']}?revision={revision}")
            assert result.status_code == 200
            assert result.json()["rows"][0]["value"] == "9007199254740998"
    third = draft_client.post(
        base + "/apply",
        json=_command(
            second, {"operation": "update", "note": ids["8"], "title": "Later draft"}, "later"
        ),
    )
    assert third.status_code == 200
    assert draft_client.post(base + "/apply", json=command).json() == applied.json()
    command["change"]["renumber"] = False
    assert draft_client.post(base + "/apply", json=command).status_code == 409
    with Session(engine) as session:
        assert session.get(NoteDefinition, eight).note_number == "8"
        assert (
            session.scalar(
                select(WorkspaceCommand.actor).where(WorkspaceCommand.year_id == year).limit(1)
            )
            == "root"
        )


def test_explicit_capture_and_auth_roles_unknown_fields(draft_client):
    company = draft_client.post(
        "/api/v1/companies", json={"code": "DRAFT-API", "name": "Synthetic", "year": 1404}
    ).json()
    year = company["year_id"]
    base = f"/api/v1/years/{year}/draft"
    assert draft_client.get(base).json() == {"exists": False, "can_capture": True}
    with Session(_engine()) as session:
        assert session.get(WorkspaceHead, year) is None
    reviewer = make_user(draft_client, "draft-reviewer", "reviewer")
    auth = draft_client.headers["Authorization"]
    draft_client.headers["Authorization"] = "Bearer " + reviewer
    assert draft_client.post(base + "/capture", json={}).status_code == 403
    draft_client.headers["Authorization"] = auth
    assert draft_client.post(base + "/capture", json={"actor": "fake"}).status_code == 422
    captured = draft_client.post(base + "/capture", json={})
    assert captured.status_code == 200, captured.text
    request = _command(
        captured.json(),
        {"operation": "insert", "title": "Synthetic", "statement": "BS", "section": "Assets"},
    )
    for extra in (
        {"actor": "fake"},
        {"graph": {}},
        {"change": {**request["change"], "rows": ["fake"]}},
    ):
        assert draft_client.post(base + "/apply", json={**request, **extra}).status_code == 422
    draft_client.headers["Authorization"] = "Bearer " + reviewer
    assert draft_client.get(base).status_code == 200
    assert (
        draft_client.post(
            base + "/preview", json={k: v for k, v in request.items() if k != "request_key"}
        ).status_code
        == 200
    )
    assert draft_client.post(base + "/apply", json=request).status_code == 403
    del draft_client.headers["Authorization"]
    assert draft_client.get(base).status_code == 401
    assert draft_client.post(base + "/apply", json=request).status_code == 401


def test_api_delete_dependencies_stale_wrong_year_and_source_drift(draft_client):
    engine = _engine()
    year, eight, _ = _graph_year(engine)
    base = f"/api/v1/years/{year}/draft"
    state = draft_client.get(base).json()
    uuid = next(n["id"] for n in state["graph"]["notes"] if n["number"] == "8")
    command = _command(state, {"operation": "delete", "note": uuid})
    preview = draft_client.post(
        base + "/preview", json={k: v for k, v in command.items() if k != "request_key"}
    )
    assert preview.json()["blockers"][0]["kind"] == "formula"
    assert draft_client.post(base + "/apply", json=command).status_code == 409
    assert (
        draft_client.post(f"/api/v1/years/{year + 100}/draft/apply", json=command).status_code
        == 404
    )
    assert draft_client.get(base + "?revision=999").status_code == 404
    with Session(engine) as session:
        session.get(NoteDefinition, eight).title = "Legacy drift"
        session.commit()
    command["change"] = {"operation": "update", "note": uuid, "title": "Draft after drift"}
    assert draft_client.post(base + "/apply", json=command).status_code == 409
    assert draft_client.get(base).json()["revision"] == 1


def test_approved_year_is_read_preview_only_even_for_admin(draft_client):
    from aram_backend.models import FiscalYear, FiscalYearStatus

    engine = _engine()
    year, eight, _ = _graph_year(engine)
    base = f"/api/v1/years/{year}/draft"
    state = draft_client.get(base).json()
    uuid = next(n["id"] for n in state["graph"]["notes"] if n["number"] == "8")
    with Session(engine) as session:
        session.get(FiscalYear, year).status = FiscalYearStatus.APPROVED
        session.commit()
    assert not draft_client.get(base).json()["can_write"]
    request = _command(state, {"operation": "update", "note": uuid, "title": "Must refuse"})
    assert (
        draft_client.post(
            base + "/preview", json={k: v for k, v in request.items() if k != "request_key"}
        ).status_code
        == 200
    )
    assert draft_client.post(base + "/apply", json=request).status_code == 409


def test_capture_approved_and_locked_year_never_creates_sidecar(draft_client):
    from sqlalchemy import func

    from aram_backend.models import (
        FiscalYear,
        FiscalYearStatus,
        WorkspaceIdentity,
        WorkspaceRevision,
    )
    from aram_backend.services.workspace_identity import capture

    created = draft_client.post(
        "/api/v1/companies",
        json={"code": "SYNTHETIC-STATUS", "name": "Synthetic status", "year": 1404},
    ).json()
    year = created["year_id"]
    engine = _engine()
    base = f"/api/v1/years/{year}/draft"
    for status in (FiscalYearStatus.APPROVED, FiscalYearStatus.LOCKED):
        with Session(engine) as session:
            session.get(FiscalYear, year).status = status
            session.commit()
        assert draft_client.get(base).json() == {"exists": False, "can_capture": False}
        assert draft_client.post(base + "/capture", json={}).status_code == 409
        with pytest.raises(ValueError, match="Draft fiscal year"):
            capture(engine, year)
        with Session(engine) as session:
            for model in (WorkspaceIdentity, WorkspaceRevision, WorkspaceHead):
                assert (
                    session.scalar(
                        select(func.count()).select_from(model).where(model.year_id == year)
                    )
                    == 0
                )
