"""Synthetic real SQLite/PG draft apply; not all-writer activation acceptance."""

from dataclasses import replace

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from aram_backend.domain.workspace_plan import Change, Note
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    NoteDefinition,
    WorkspaceHead,
    WorkspaceIdentity,
)
from aram_backend.services.note_engine import evaluate_workspace_note
from aram_backend.services.workspace_editing import WorkspaceEditError, apply_change
from aram_backend.services.workspace_identity import capture, reconstruct
from test_note_engine import _row, _seed
from test_statement_build import _note
from test_workspace_identity import identity_engine as identity_engine


def _graph_year(engine):
    with Session(engine) as session:
        year = _seed(session)
        notes = []
        for number in range(1, 11):
            note = _note(session, year, str(number), f"Synthetic {number}", "BS", "Assets")
            notes.append(note)
            if number == 8:
                _row(session, note, 0, "Exact amount", "9007199254740993")
            if number == 10:
                _row(session, note, 0, "Derived", 'note("8",0)+5')
        year_id, old_eight = year.id, notes[7].id
        session.commit()
    return year_id, old_eight, capture(engine, year_id)


def _apply(engine, year, receipt, key, change):
    return apply_change(
        engine, year, receipt["revision"], receipt["digest"], "synthetic-server-actor", key, change
    )


def test_insert_renumber_actual_engine_history_and_replay(identity_engine):
    engine = identity_engine
    year, old_eight, before = _graph_year(engine)
    source = before["document"]["source"]
    ids = before["document"]["identities"]
    derived_uuid = ids[next(n["identity"] for n in source["notes"] if n["number"] == "10")]
    eight_uuid = ids[f"legacy-note:{old_eight}"]
    change = Change(
        "insert",
        "client-placeholder",
        position=7,
        renumber=True,
        inserted=Note("client-placeholder", None, 7, "", "Synthetic inserted", "BS", "Assets"),
    )
    after = _apply(engine, year, before, "insert", change)
    assert after["revision"] == 2
    assert after["document"]["source"] == source
    graph = after["document"]["editor_graph"]
    assert next(n for n in graph["notes"] if n["id"] == eight_uuid)["number"] == "9"
    inserted_uuid = next(n["id"] for n in graph["notes"] if n["title"] == "Synthetic inserted")
    assert inserted_uuid != "client-placeholder"
    with Session(engine) as session:
        assert session.get(NoteDefinition, old_eight).note_number == "8"
        assert session.get(WorkspaceIdentity, inserted_uuid).legacy_id is None
        for revision in (1, 2):
            assert (
                evaluate_workspace_note(session, year, revision, derived_uuid)["rows"][0]["value"]
                == "9007199254740998"
            )
        assert evaluate_workspace_note(session, year, 2, inserted_uuid)["rows"] == []
        assert reconstruct(session, year, 1) == before
    child_change = Change(
        "insert",
        "child-placeholder",
        parent=eight_uuid,
        inserted=Note("child-placeholder", eight_uuid, 0, "1", "Synthetic child", "BS", "Assets"),
    )
    third = _apply(engine, year, after, "child", child_change)
    assert any(n["parent"] == eight_uuid for n in third["document"]["editor_graph"]["notes"])
    assert _apply(engine, year, before, "insert", change) == after
    with pytest.raises(WorkspaceEditError, match="different command"):
        _apply(engine, year, before, "insert", replace(change, renumber=False))


def test_stale_source_status_and_head_refused_without_writes(identity_engine):
    engine = identity_engine
    year, eight, receipt = _graph_year(engine)
    change = Change(
        "update", receipt["document"]["identities"][f"legacy-note:{eight}"], title="Draft title"
    )
    with Session(engine) as session:
        session.get(NoteDefinition, eight).title = "Live edit"
        session.commit()
    with pytest.raises(WorkspaceEditError, match="live source changed"):
        _apply(engine, year, receipt, "stale-source", change)
    second = capture(engine, year)
    after = _apply(engine, year, second, "good", change)
    with pytest.raises(WorkspaceEditError, match="stale"):
        _apply(engine, year, second, "stale-head", change)
    with Session(engine) as session:
        session.get(NoteDefinition, eight).title = "Later live edit"
        session.commit()
    with pytest.raises(ValueError, match="explicit reconciliation"):
        capture(engine, year)
    with Session(engine) as session:
        assert reconstruct(session, year, after["revision"]) == after
        session.get(FiscalYear, year).status = FiscalYearStatus.APPROVED
        session.commit()
    with pytest.raises(WorkspaceEditError, match="Draft fiscal year"):
        _apply(engine, year, after, "approved", change)


def test_late_command_failure_rolls_back_uuid_graph_head_and_receipt(identity_engine):
    engine = identity_engine
    year, _, receipt = _graph_year(engine)
    change = Change(
        "insert",
        "placeholder",
        position=0,
        inserted=Note("placeholder", None, 0, "", "Synthetic new", "BS", "Assets"),
    )
    with engine.connect() as connection:
        counts = {
            table: connection.scalar(text(f"SELECT COUNT(*) FROM {table}"))
            for table in ("workspace_identities", "workspace_revisions", "workspace_commands")
        }

    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO workspace_commands"):
            raise RuntimeError("synthetic late editor failure")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="late editor failure"):
            _apply(engine, year, receipt, "retry", change)
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    with Session(engine) as session:
        assert session.get(WorkspaceHead, year).revision == 1
        for table, count in counts.items():
            assert session.scalar(text(f"SELECT COUNT(*) FROM {table}")) == count
    assert _apply(engine, year, receipt, "retry", change)["revision"] == 2


def test_two_commands_one_head_and_identical_retry_are_serialized(identity_engine):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    engine = identity_engine
    year, eight, receipt = _graph_year(engine)
    change = Change(
        "update",
        receipt["document"]["identities"][f"legacy-note:{eight}"],
        title="Concurrent draft",
    )
    barrier = Barrier(2)

    def attempt(key):
        barrier.wait(timeout=10)
        try:
            return _apply(engine, year, receipt, key, change)
        except WorkspaceEditError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt, key) for key in ("first", "second")]
        results = [future.result(15) for future in futures]
    assert sum(isinstance(result, dict) for result in results) == 1
    winner = next(result for result in results if isinstance(result, dict))
    barrier = Barrier(2)
    receipt = winner
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt, "same") for _ in range(2)]
        results = [future.result(15) for future in futures]
    assert results[0] == results[1]
    with engine.begin() as connection:
        with pytest.raises(DBAPIError, match="immutable"):
            with connection.begin_nested():
                connection.execute(text("UPDATE workspace_commands SET revision=revision"))


def test_apply_serializes_legacy_writer_then_refuses_new_stale_source(identity_engine, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from aram_backend.services import workspace_editing as service

    engine = identity_engine
    year, eight, receipt = _graph_year(engine)
    change = Change(
        "update", receipt["document"]["identities"][f"legacy-note:{eight}"], title="Draft title"
    )
    held, release, attempted, finished = Event(), Event(), Event(), Event()
    original = service.read_source

    def read_held(session, year_id):
        held.set()
        assert release.wait(10)
        return original(session, year_id)

    def observe(connection, cursor, statement, parameters, context, many):
        if statement.startswith("UPDATE note_definitions"):
            attempted.set()

    def writer():
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE note_definitions SET title='Synthetic live concurrent' WHERE id=:id"),
                {"id": eight},
            )
        finished.set()

    monkeypatch.setattr(service, "read_source", read_held)
    event.listen(engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            applying = pool.submit(_apply, engine, year, receipt, "race", change)
            assert held.wait(10)
            writing = pool.submit(writer)
            try:
                assert attempted.wait(10)
                assert not finished.wait(0.2)
            finally:
                release.set()
            result = applying.result(15)
            writing.result(15)
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    with pytest.raises(WorkspaceEditError, match="live source changed"):
        _apply(engine, year, result, "new-request", change)
    assert _apply(engine, year, receipt, "race", change) == result
    with Session(engine) as session:
        assert session.get(NoteDefinition, eight).title == "Synthetic live concurrent"
        assert reconstruct(session, year, result["revision"]) == result


def test_wrong_year_digest_and_dependent_delete_do_not_mutate(identity_engine):
    engine = identity_engine
    year, eight, receipt = _graph_year(engine)
    change = Change("delete", receipt["document"]["identities"][f"legacy-note:{eight}"])
    for target_year, digest, error in (
        (year + 100, receipt["digest"], "Draft fiscal year"),
        (year, "0" * 64, "digest differs"),
        (year, receipt["digest"], "blocks deletion"),
    ):
        with pytest.raises(WorkspaceEditError, match=error):
            apply_change(engine, target_year, 1, digest, "synthetic-actor", "reject", change)
    with Session(engine) as session:
        assert session.get(WorkspaceHead, year).revision == 1
        assert session.scalar(text("SELECT COUNT(*) FROM workspace_commands")) == 0


def test_same_value_new_ledger_version_invalidates_draft_source_epoch(identity_engine):
    from aram_backend.models import LedgerBalance

    engine = identity_engine
    year, eight, before = _graph_year(engine)
    change = Change(
        "update", before["document"]["identities"][f"legacy-note:{eight}"], title="Draft"
    )
    with Session(engine) as session:
        balances = session.scalars(select(LedgerBalance).where(LedgerBalance.year_id == year)).all()
        assert balances
        for balance in balances:
            balance.import_version += 1
        session.commit()
    with pytest.raises(WorkspaceEditError, match="live source changed"):
        _apply(engine, year, before, "same-values-new-version", change)
    after = capture(engine, year)
    assert after["document"]["source"]["balances"] == before["document"]["source"]["balances"]
    assert (
        after["document"]["source"]["source_epoch"] != before["document"]["source"]["source_epoch"]
    )
    assert after["revision"] == 2


def test_receipt_migration_roundtrip_and_populated_downgrade_refusal(identity_engine):
    from alembic import command

    from aram_backend.services.schema import alembic_config

    engine = identity_engine
    url = engine.url.render_as_string(hide_password=False).replace("%3D", "=")
    config = alembic_config(url)
    command.downgrade(config, "20261203_17")
    command.upgrade(config, "head")
    year, eight, before = _graph_year(engine)
    change = Change(
        "update", before["document"]["identities"][f"legacy-note:{eight}"], title="Draft"
    )
    after = _apply(engine, year, before, "migration", change)
    with pytest.raises(RuntimeError, match="command receipts exist"):
        command.downgrade(config, "20261203_17")
    with engine.begin() as connection:
        if engine.dialect.name == "sqlite":
            sql = "INSERT OR REPLACE INTO workspace_commands SELECT * FROM workspace_commands"
        else:
            sql = "INSERT INTO workspace_commands SELECT * FROM workspace_commands ON CONFLICT (year_id,actor,request_key) DO UPDATE SET revision=EXCLUDED.revision"
        with pytest.raises(DBAPIError, match="immutable"):
            with connection.begin_nested():
                connection.execute(text(sql))
    assert _apply(engine, year, before, "migration", change) == after
