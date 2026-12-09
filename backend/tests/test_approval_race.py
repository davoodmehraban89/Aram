"""PH1-03b: real authenticated HTTP races, committed and freshly reread."""

import csv
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from io import StringIO
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from aram_backend.database import get_session
from aram_backend.main import app
from aram_backend.models import (
    AuditEntry,
    FinancialStatement,
    FiscalYear,
    FiscalYearStatus,
    LedgerBalance,
    NoteDefinition,
    SourceDocument,
)
from aram_backend.services.audit import verify_chain
from conftest import login
from test_approval_gate import _balanced
from test_workspace_identity import identity_engine as identity_engine


@pytest.mark.parametrize("first", ["source", "approval"])
@pytest.mark.parametrize("mutation", ["note", "ledger"])
def test_input_approval_commit_race(identity_engine, first, mutation, monkeypatch, tmp_path):
    engine = identity_engine
    with Session(engine) as session:
        year, note = _balanced(session)
        year_id, note_id = year.id, note.id
        from aram_backend.services.build_manifest import ledger_digest

        retained_statements = [
            (item.id, item.version, item.presentation_json)
            for item in session.scalars(
                select(FinancialStatement).where(FinancialStatement.year_id == year_id)
            )
        ]
        ledger_rows = list(
            session.scalars(select(LedgerBalance).where(LedgerBalance.year_id == year_id))
        )
        retained_ledger = ledger_digest(ledger_rows)
        content = StringIO()
        sheet = csv.writer(content)
        from aram_backend.services.ledger_onboarding import HEADERS

        sheet.writerow(HEADERS)
        for row in ledger_rows:
            sheet.writerow(
                [
                    row.subsidiary_code,
                    row.general_code,
                    "Synthetic changed account",
                    year.year,
                    "O",
                    "",
                    "",
                    "",
                    "",
                    str(row.opening),
                    str(row.debit),
                    str(row.credit),
                    str(row.closing),
                ]
            )
        session.commit()

    from aram_backend.config import Settings

    monkeypatch.setattr(
        "aram_backend.statement_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    winner_flushed, release_winner, loser_started = Event(), Event(), Event()
    connections = {}

    def sessions():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    def pause_winner(session, _context):
        # This hook observes real database flushes; never replaces controls,
        # freshness, source operations, authorization, commit or HTTP handlers.
        is_source = any(
            isinstance(obj, NoteDefinition) and obj.title == "Synthetic concurrent input"
            for obj in session.dirty
        )
        is_ledger = any(
            isinstance(obj, LedgerBalance) and obj.import_version == 2 for obj in session.new
        )
        if first == "source" and (
            (mutation == "note" and is_source) or (mutation == "ledger" and is_ledger)
        ):
            connections["winner"] = session.connection().connection.driver_connection
            winner_flushed.set()
            assert release_winner.wait(20), "test did not release winning transaction"

    from aram_backend.services import approval_freshness

    real_freshness = approval_freshness.stale_build_reason

    def pause_after_freshness(session, year):
        reason = real_freshness(session, year)
        if first == "approval":
            assert reason is None
            connections["winner"] = session.connection().connection.driver_connection
            winner_flushed.set()
            assert release_winner.wait(20), "test did not release checked approval"
        return reason

    monkeypatch.setattr(approval_freshness, "stale_build_reason", pause_after_freshness)

    def observe_loser(connection, _cursor, statement, _parameters, _context, _many):
        if winner_flushed.is_set() and not release_winner.is_set():
            if connection.connection.driver_connection is not connections.get("winner"):
                connections["loser"] = connection.connection.driver_connection
                loser_started.set()

    app.dependency_overrides[get_session] = sessions
    event.listen(Session, "after_flush", pause_winner)
    event.listen(engine, "before_cursor_execute", observe_loser)
    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/v1/users",
                    json={
                        "username": "root",
                        "password": "supersecret",  # pragma: allowlist secret - synthetic isolated bootstrap
                    },
                ).status_code
                == 200
            )
            token = login(client, "root", "supersecret")
            headers = {"Authorization": f"Bearer {token}"}

            def request(kind):
                # A separate client/request owns a separate dependency Session.
                with TestClient(app) as peer:
                    if kind == "source" and mutation == "ledger":
                        return peer.post(
                            f"/api/v1/years/{year_id}/ledger",
                            headers=headers,
                            data={"strict": "true"},
                            files={
                                "file": ("synthetic-race.csv", content.getvalue().encode("utf-8"))
                            },
                        )
                    if kind == "source":
                        return peer.put(
                            f"/api/v1/years/{year_id}/notes/{note_id}",
                            headers=headers,
                            json={"title": "Synthetic concurrent input"},
                        )
                    return peer.post(f"/api/v1/years/{year_id}/approve", headers=headers)

            other = "approval" if first == "source" else "source"
            with ThreadPoolExecutor(max_workers=2) as pool:
                winner = pool.submit(request, first)
                try:
                    if not winner_flushed.wait(15):
                        if winner.done():
                            failed = winner.result()
                            pytest.fail(
                                f"winner returned before pause: {failed.status_code} {failed.text}"
                            )
                        pytest.fail("winner did not reach precommit pause")
                    loser = pool.submit(request, other)
                    assert loser_started.wait(10), "loser did not use independent DB connection"
                    assert connections["winner"] is not connections["loser"]
                    if first == "approval":
                        # Approval has already validated its fingerprint but has
                        # NOT flushed status. Source must remain blocked until
                        # that decision commits, not race after a stale precheck.
                        try:
                            premature = loser.result(timeout=1)
                        except TimeoutError:
                            pass
                        else:
                            pytest.fail(
                                f"input escaped checked approval: {premature.status_code} {premature.text}"
                            )
                finally:
                    release_winner.set()
                results = {first: winner.result(timeout=20), other: loser.result(timeout=20)}

        with Session(engine) as fresh:
            year = fresh.get(FiscalYear, year_id)
            notes = list(
                fresh.scalars(
                    select(NoteDefinition).where(
                        NoteDefinition.year_id == year_id,
                        NoteDefinition.title == "Synthetic concurrent input",
                    )
                )
            )
            audit = fresh.scalar(
                select(AuditEntry)
                .where(AuditEntry.year_id == year_id, AuditEntry.action == "approve")
                .order_by(AuditEntry.id.desc())
            )
            assert verify_chain(fresh)
            assert [
                (item.id, item.version, item.presentation_json)
                for item in fresh.scalars(
                    select(FinancialStatement).where(FinancialStatement.year_id == year_id)
                )
            ] == retained_statements
            assert (
                ledger_digest(
                    list(
                        fresh.scalars(
                            select(LedgerBalance).where(
                                LedgerBalance.year_id == year_id, LedgerBalance.import_version == 1
                            )
                        )
                    )
                )
                == retained_ledger
            )
            if first == "source":
                assert results["source"].status_code == 200, results["source"].text
                assert results["approval"].status_code == 422, results["approval"].text
                assert year.status == FiscalYearStatus.DRAFT
                if mutation == "note":
                    assert len(notes) == 1
                else:
                    assert len(
                        list(
                            fresh.scalars(
                                select(LedgerBalance).where(
                                    LedgerBalance.year_id == year_id,
                                    LedgerBalance.import_version == 2,
                                )
                            )
                        )
                    ) == len(ledger_rows)
                    assert (
                        len(
                            list(
                                fresh.scalars(
                                    select(SourceDocument).where(SourceDocument.year_id == year_id)
                                )
                            )
                        )
                        == 2
                    )
                assert audit.payload_json["reason"] == "build_inputs_changed"
                assert audit.payload_json["statement_versions"]
            else:
                assert results["approval"].json() == {"approved": True, "status": "Approved"}
                assert results["source"].status_code == 409, results["source"].text
                assert "approved" in results["source"].json()["detail"].lower()
                assert year.status == FiscalYearStatus.APPROVED
                assert notes == []
                assert (
                    list(
                        fresh.scalars(
                            select(LedgerBalance).where(
                                LedgerBalance.year_id == year_id, LedgerBalance.import_version == 2
                            )
                        )
                    )
                    == []
                )
                assert (
                    len(
                        list(
                            fresh.scalars(
                                select(SourceDocument).where(SourceDocument.year_id == year_id)
                            )
                        )
                    )
                    == 1
                )
    finally:
        release_winner.set()
        event.remove(Session, "after_flush", pause_winner)
        event.remove(engine, "before_cursor_execute", observe_loser)
        app.dependency_overrides.pop(get_session, None)


def test_raw_writes_cannot_escape_protected_owner(identity_engine):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    with Session(identity_engine) as session:
        year, note = _balanced(session)
        year_id, note_id = year.id, note.id
        session.commit()
    from aram_backend.services.approval import approve_year

    with Session(identity_engine) as session:
        assert approve_year(session, year_id).approved
        session.commit()
    for sql in (
        "UPDATE note_definitions SET title='tampered' WHERE id=:note",
        "DELETE FROM note_definitions WHERE id=:note",
        "UPDATE ledger_balances SET account_name='tampered' WHERE year_id=:year",
        "UPDATE mapping_rules SET mapping_type='debit' WHERE year_id=:year",
        "UPDATE source_documents SET filename='tampered.csv' WHERE year_id=:year",
        # An UPDATE that moves ownership must check OLD as well as NEW.
        "UPDATE note_definitions SET year_id=(SELECT id FROM fiscal_years WHERE id<>:year LIMIT 1) WHERE id=:note",
    ):
        with pytest.raises(DBAPIError), identity_engine.begin() as connection:
            connection.execute(text(sql), {"note": note_id, "year": year_id})
    with Session(identity_engine) as fresh:
        assert fresh.get(FiscalYear, year_id).status == FiscalYearStatus.APPROVED
        assert fresh.get(NoteDefinition, note_id).year_id == year_id
        assert verify_chain(fresh)


def test_repeatable_read_old_snapshot_cannot_approve_new_input(identity_engine):
    from sqlalchemy.exc import DBAPIError

    if identity_engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL repeatable-read serialization contract")
    with Session(identity_engine) as session:
        year, note = _balanced(session)
        year_id, note_id = year.id, note.id
        session.commit()
    from aram_backend.services.approval import approve_year

    with identity_engine.connect().execution_options(
        isolation_level="REPEATABLE READ"
    ) as connection:
        with Session(bind=connection) as old:
            assert old.get(FiscalYear, year_id).status == FiscalYearStatus.DRAFT
            with Session(identity_engine) as writer:
                writer.get(NoteDefinition, note_id).title = "Synthetic later committed input"
                writer.commit()
            with pytest.raises(DBAPIError) as exc:
                approve_year(old, year_id)
            assert exc.value.orig.sqlstate == "40001"
            old.rollback()
    with Session(identity_engine) as fresh:
        assert fresh.get(FiscalYear, year_id).status == FiscalYearStatus.DRAFT
        assert fresh.get(NoteDefinition, note_id).title == "Synthetic later committed input"
