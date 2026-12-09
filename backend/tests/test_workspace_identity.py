"""Synthetic draft sidecar tests; no assertion of runtime cutover readiness."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from aram_backend.services.schema import upgrade_to_head
from aram_backend.services.workspace_identity import capture, reconstruct
from test_note_engine import _row, _seed
from test_statement_build import _note


@pytest.fixture(params=["sqlite", "postgresql"])
def identity_engine(request, tmp_path):
    url = f"sqlite:///{tmp_path / 'identity.db'}"
    if request.param == "postgresql":
        url = os.environ.get("ARAM_IDENTITY_POSTGRES_URL")
        if not url:
            pytest.skip("set ARAM_IDENTITY_POSTGRES_URL for a disposable real PostgreSQL DB")
    admin = None
    schema = "identity_" + uuid4().hex
    if request.param == "postgresql":
        admin = create_engine(url)
        with admin.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        url = (
            make_url(url)
            .update_query_dict({"options": f"-csearch_path={schema}"})
            .render_as_string(hide_password=False)
            .replace("%3D", "=")
        )
    engine = create_engine(url)
    upgrade_to_head(url)
    yield engine
    engine.dispose()
    if admin:
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def test_capture_retry_history_and_raw_immutability(identity_engine):
    engine = identity_engine
    with Session(engine) as session:
        year = _seed(session)
        note = _note(session, year, "8", "Synthetic identity", "BS", "Assets")
        note.configuration_json = {**note.configuration_json, "unknown": {"keep": [None, 7]}}
        row = _row(session, note, 0, "Synthetic amount", "100")
        year_id, note_id, row_id = year.id, note.id, row.id
        session.commit()
    first = capture(engine, year_id)
    assert capture(engine, year_id) == first
    assert first["document"]["source"]["notes"][0]["legacy_id"] == note_id
    key = f"legacy-row:{row_id}"
    with Session(engine) as session:
        from aram_backend.models import NoteDefinition

        session.get(NoteDefinition, note_id).title = "Synthetic renamed"
        session.commit()
    second = capture(engine, year_id)
    assert second["revision"] == 2
    assert second["document"]["identities"][key] == first["document"]["identities"][key]
    with Session(engine) as session:
        assert reconstruct(session, year_id, 1) == first
    for table in ("workspace_identities", "workspace_revisions"):
        for operation in (f"DELETE FROM {table}", f"UPDATE {table} SET year_id = year_id"):
            with pytest.raises(DBAPIError), engine.begin() as connection:
                connection.execute(text(operation))


def test_mapping_configuration_and_exact_diagnostic(identity_engine):
    from aram_backend.models import MappingRule

    engine = identity_engine
    with Session(engine) as session:
        year = _seed(session)
        note = _note(session, year, "8", "Synthetic unresolved", "BS", "Assets")
        row = _row(session, note, 0, "Synthetic unresolved row", 'note("999",0)')
        mapping = MappingRule(
            year_id=year.id,
            rule_key="synthetic-sidecar",
            account_code="synthetic-sidecar",
            target_note_id=note.id,
            mapping_type="closing",
        )
        session.add(mapping)
        session.flush()
        year_id, row_id, mapping_id, note_id = year.id, row.id, mapping.id, note.id
        session.commit()
    result = capture(engine, year_id)["document"]
    assert result["identities"][f"legacy-mapping:{mapping_id}"]
    assert result["source"]["mappings"][0]["target_note_id"] == note_id
    diagnostic = result["diagnostics"][0]
    assert diagnostic["row_id"] == f"legacy-row:{row_id}"
    assert diagnostic["column"] == "formula_logic"
    assert diagnostic["expression"] == 'note("999",0)'
