"""Synthetic draft sidecar tests; no assertion of runtime cutover readiness."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from aram_backend.database import build_engine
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
    engine = build_engine(url)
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


def _formula_year(engine):
    with Session(engine) as session:
        year = _seed(session)
        seven = _note(session, year, "7", "Synthetic seven", "BS", "Assets")
        _row(session, seven, 0, "Seven", "7")
        eight = _note(session, year, "8", "Synthetic original eight", "BS", "Assets")
        target = _row(session, eight, 0, "Amount", "9007199254740993")
        derived = _note(session, year, "10", "Synthetic derived", "BS", "Assets")
        row = _row(session, derived, 0, "Derived", 'note("8",0)+5')
        result = year.id, eight.id, target.id, derived.id, row.id
        session.commit()
        return result


def test_real_engine_insert_between_seven_eight_retains_uuid_value_and_arithmetic(identity_engine):
    from aram_backend.models import FiscalYear, NoteDefinition, NoteRow
    from aram_backend.services.note_engine import evaluate_note

    engine = identity_engine
    year, eight_id, target_id, derived_id, row_id = _formula_year(engine)
    with Session(engine) as session:
        original = evaluate_note(session, derived_id)
    first = capture(engine, year)
    with Session(engine) as session:
        assert (
            evaluate_note(session, derived_id, workspace_revision=1)["rows"][0]["value"]
            == original["rows"][0]["value"]
        )
        session.get(NoteDefinition, eight_id).note_number = "9"
        inserted = _note(
            session, session.get(FiscalYear, year), "8", "Synthetic inserted", "BS", "Assets"
        )
        _row(session, inserted, 0, "Different amount", "900")
        session.commit()
    second = capture(engine, year)
    row_uuid = first["document"]["identities"][f"legacy-row:{row_id}"]
    first_target = first["document"]["bindings"][row_uuid]["calls"][0]
    assert second["document"]["bindings"][row_uuid]["calls"][0] == first_target
    assert first_target["row"] == first["document"]["identities"][f"legacy-row:{target_id}"]
    with Session(engine) as session:
        assert session.get(NoteDefinition, eight_id).note_number == "9"
        assert evaluate_note(session, derived_id)["rows"][0]["value"] == "905"
        assert (
            evaluate_note(session, derived_id, workspace_revision=2)["rows"][0]["value"]
            == "9007199254740998"
        )
        assert (
            evaluate_note(session, derived_id, workspace_revision=1)["rows"][0]["value"]
            == "9007199254740998"
        )
        session.get(NoteRow, row_id).formula_logic = 'note("8",0)+6'
        session.commit()
    third = capture(engine, year)
    assert third["document"]["bindings"][row_uuid]["calls"][0] == first_target
    with Session(engine) as session:
        assert (
            evaluate_note(session, derived_id, workspace_revision=3)["rows"][0]["value"]
            == "9007199254740999"
        )


def test_late_failure_rolls_back_all_sidecar_rows_then_retry(identity_engine):
    from sqlalchemy import event

    engine = identity_engine
    year, *_ = _formula_year(engine)

    def fail_late(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO workspace_revisions"):
            raise RuntimeError("synthetic late failure")

    event.listen(engine, "before_cursor_execute", fail_late)
    try:
        with pytest.raises(RuntimeError, match="synthetic late failure"):
            capture(engine, year)
    finally:
        event.remove(engine, "before_cursor_execute", fail_late)
    with engine.connect() as connection:
        for table in ("workspace_heads", "workspace_identities", "workspace_revisions"):
            assert connection.scalar(text(f"SELECT COUNT(*) FROM {table}")) == 0
    assert capture(engine, year)["revision"] == 1


def test_simultaneous_captures_serialize_same_receipt(identity_engine, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from aram_backend.services import workspace_identity as service

    engine = identity_engine
    year, *_ = _formula_year(engine)
    inside, release, second_started = Event(), Event(), Event()
    original = service.read_legacy_snapshot

    def held(session, year_id):
        if not inside.is_set():
            inside.set()
            assert release.wait(10)
        return original(session, year_id)

    def second_capture():
        second_started.set()
        return capture(engine, year)

    monkeypatch.setattr(service, "read_legacy_snapshot", held)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(capture, engine, year)
        assert inside.wait(10)
        second = pool.submit(second_capture)
        assert second_started.wait(10)
        try:
            assert not second.done()
        finally:
            release.set()
        assert first.result(15) == second.result(15)


def test_capture_serializes_legacy_writer_without_shared_service(identity_engine, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from sqlalchemy import event

    from aram_backend.services import workspace_identity as service

    engine = identity_engine
    year, eight, *_ = _formula_year(engine)
    inside, release, attempted, finished = Event(), Event(), Event(), Event()
    original = service.read_legacy_snapshot

    def held(session, year_id):
        inside.set()
        assert release.wait(10)
        return original(session, year_id)

    def observe(connection, cursor, statement, parameters, context, many):
        if statement.startswith("UPDATE note_definitions"):
            attempted.set()

    def write_legacy():
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE note_definitions SET title = :title WHERE id = :id"),
                {"title": "Synthetic concurrent rename", "id": eight},
            )
        finished.set()

    monkeypatch.setattr(service, "read_legacy_snapshot", held)
    event.listen(engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            capturing = pool.submit(capture, engine, year)
            assert inside.wait(10)
            writer = pool.submit(write_legacy)
            try:
                assert attempted.wait(10)
                assert not finished.wait(0.2)
            finally:
                release.set()
            before = capturing.result(15)
            writer.result(15)
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert (
        next(n for n in before["document"]["source"]["notes"] if n["legacy_id"] == eight)["title"]
        == "Synthetic original eight"
    )
    after = capture(engine, year)
    assert after["revision"] == 2
    assert (
        next(n for n in after["document"]["source"]["notes"] if n["legacy_id"] == eight)["title"]
        == "Synthetic concurrent rename"
    )


def test_empty_downgrade_upgrade_and_populated_refusal(identity_engine):
    from alembic import command

    from aram_backend.services.schema import alembic_config

    engine = identity_engine
    url = engine.url.render_as_string(hide_password=False).replace("%3D", "=")
    config = alembic_config(url)
    command.downgrade(config, "20261203_16")
    command.upgrade(config, "head")
    year, *_ = _formula_year(engine)
    receipt = capture(engine, year)
    with pytest.raises(RuntimeError, match="workspace history exists"):
        command.downgrade(config, "20261203_16")
    with Session(engine) as session:
        assert reconstruct(session, year, 1) == receipt


def test_capture_preserves_every_legacy_table_and_source_digest(identity_engine):
    from hashlib import sha256

    from sqlalchemy import inspect

    engine = identity_engine
    year, *_ = _formula_year(engine)

    def digest():
        with engine.connect() as connection:
            tables = sorted(
                name
                for name in inspect(connection).get_table_names()
                if not name.startswith("workspace_")
            )
            values = [
                (
                    table,
                    sorted(
                        repr(tuple(row))
                        for row in connection.execute(text(f'SELECT * FROM "{table}"'))
                    ),
                )
                for table in tables
            ]
            return sha256(repr(values).encode()).hexdigest()

    before = digest()
    capture(engine, year)
    assert digest() == before
    capture(engine, year)
    assert digest() == before


def test_reconstruction_refuses_foreign_year_identity_even_with_valid_document_digest(
    identity_engine,
):
    import copy
    from hashlib import sha256

    from aram_backend.models import WorkspaceRevision
    from aram_backend.services.workspace_identity import canonical

    engine = identity_engine
    year, *_ = _formula_year(engine)
    first = capture(engine, year)
    forged = copy.deepcopy(first["document"])
    first_key = next(iter(forged["identities"]))
    forged["identities"][first_key] = str(uuid4())
    encoded = canonical(forged)
    with Session(engine) as session:
        session.add(
            WorkspaceRevision(
                year_id=year,
                revision=2,
                source_fingerprint="0" * 64,
                document=encoded,
                digest=sha256(encoded.encode()).hexdigest(),
            )
        )
        session.commit()
        with pytest.raises(ValueError, match="outside this year"):
            reconstruct(session, year, 2)


def test_unresolved_revision_never_forgets_original_destination(identity_engine):
    from aram_backend.models import FiscalYear, NoteDefinition, NoteRow
    from aram_backend.services.note_engine import NoteEngineError, evaluate_note

    engine = identity_engine
    year, eight, target, derived, row = _formula_year(engine)
    first = capture(engine, year)
    row_uuid = first["document"]["identities"][f"legacy-row:{row}"]
    with Session(engine) as session:
        session.get(NoteDefinition, eight).note_number = "9"
        replacement = _note(
            session, session.get(FiscalYear, year), "8", "Synthetic replacement", "BS", "Assets"
        )
        _row(session, replacement, 0, "Wrong destination", "900")
        session.delete(session.get(NoteRow, target))
        session.commit()
    second = capture(engine, year)
    assert row_uuid not in second["document"]["bindings"]
    assert second["document"]["decisions"][row_uuid] == first["document"]["decisions"][row_uuid]
    with Session(engine) as session:
        session.get(NoteDefinition, derived).title = "Unrelated synthetic rename"
        session.commit()
    third = capture(engine, year)
    assert third["document"]["diagnostics"]
    assert row_uuid not in third["document"]["bindings"]
    with Session(engine) as session:
        with pytest.raises(NoteEngineError, match="missing persisted row binding"):
            evaluate_note(session, derived, workspace_revision=3)
        assert (
            evaluate_note(session, derived, workspace_revision=1)["rows"][0]["value"]
            == "9007199254740998"
        )


def test_captured_legacy_id_cannot_be_reused_and_deleted_root_stays_evaluable(identity_engine):
    from aram_backend.models import NoteDefinition, NoteRow
    from aram_backend.services.note_engine import evaluate_note

    engine = identity_engine
    year, eight, target, *_ = _formula_year(engine)
    capture(engine, year)
    with Session(engine) as session:
        session.delete(session.get(NoteRow, target))
        session.delete(session.get(NoteDefinition, eight))
        session.commit()
    with engine.begin() as connection:
        # Same note PK, even with a different title/creation time, cannot inherit UUID.
        with pytest.raises(DBAPIError, match="cannot be reused"):
            with connection.begin_nested():
                connection.execute(
                    text(
                        "INSERT INTO note_definitions (id,year_id,note_number,version,title,configuration_json,created_at,updated_at) VALUES (:id,:year,'8',1,'Replacement','{}',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
                    ),
                    {"id": eight, "year": year},
                )
    with Session(engine) as session:
        result = evaluate_note(session, eight, workspace_revision=1, workspace_year_id=year)
        assert result["rows"][0]["value"] == "9007199254740993"


def test_sqlite_replace_cannot_overwrite_revision_or_uuid(identity_engine):
    engine = identity_engine
    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite replacement syntax; PostgreSQL UPDATE already guarded")
    year, *_ = _formula_year(engine)
    first = capture(engine, year)
    for table in ("workspace_identities", "workspace_revisions"):
        with pytest.raises(DBAPIError, match="immutable"), engine.begin() as connection:
            connection.execute(text(f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}"))
    with Session(engine) as session:
        assert reconstruct(session, year, 1) == first


def test_real_engine_wraps_persisted_formula_errors_with_note_row_context(identity_engine):
    from aram_backend.models import NoteRow
    from aram_backend.services.note_engine import NoteEngineError, evaluate_note

    engine = identity_engine
    year, _, _, derived, row = _formula_year(engine)
    with Session(engine) as session:
        session.get(NoteRow, row).formula_logic = "1/0"
        session.commit()
    capture(engine, year)
    with Session(engine) as session:
        for options in ({}, {"workspace_revision": 1}):
            with pytest.raises(NoteEngineError, match="note 10 row 0"):
                evaluate_note(session, derived, **options)


def test_highest_row_id_reuse_is_explicitly_refused(identity_engine):
    from aram_backend.models import NoteRow

    engine = identity_engine
    year, _, _, derived, row = _formula_year(engine)
    capture(engine, year)
    with Session(engine) as session:
        session.delete(session.get(NoteRow, row))
        session.commit()
    # SQLite automatic allocation reuses the retired maximum; PostgreSQL test
    # explicitly requests it (its sequence would ordinarily allocate a new ID).
    columns = "note_id,row_order,label,formula_logic,created_at,updated_at"
    values = ":note,0,'Replacement','999',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP"
    if engine.dialect.name == "postgresql":
        columns, values = "id," + columns, ":row," + values
    with pytest.raises(DBAPIError, match="cannot be reused"), engine.begin() as connection:
        connection.execute(
            text(f"INSERT INTO note_rows ({columns}) VALUES ({values})"),
            {"note": derived, "row": row},
        )
