"""Synthetic opt-in refusal, including raw SQL and MVCC snapshot boundaries."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from aram_backend.domain.workspace_plan import Change
from aram_backend.ingestion import register_source_document
from aram_backend.models import FiscalYear
from aram_backend.services.source_store import SourceStore
from aram_backend.services.workspace_editing import apply_change
from aram_backend.services.workspace_identity import capture, reconstruct
from aram_backend.services.workspace_sealing import WorkspaceSealedError, seal_legacy_writes
from test_note_engine import _row, _seed
from test_statement_build import _note
from test_workspace_identity import identity_engine as identity_engine


def _setup(engine):
    with Session(engine) as session:
        year = _seed(session)
        note = _note(session, year, "8", "Synthetic sealed", "BS", "Assets")
        row = _row(session, note, 0, "Exact synthetic", "9007199254740993")
        ids = year.id, note.id, row.id, year.company_id
        session.commit()
    receipt = capture(engine, ids[0])
    return (*ids, receipt)


def _seal(engine, year, receipt):
    return seal_legacy_writes(
        engine, year, receipt["revision"], receipt["digest"], "synthetic-actor"
    )


def test_opt_in_history_and_draft_editor_continue(identity_engine):
    engine = identity_engine
    year, note, _, _, receipt = _setup(engine)
    # Plain capture is NOT activation and does not block legacy edits.
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE note_definitions SET title='Unsealed' WHERE id=:id"), {"id": note}
        )
    receipt = capture(engine, year)
    seal = _seal(engine, year, receipt)
    assert _seal(engine, year, receipt) == seal
    with pytest.raises(WorkspaceSealedError, match="different workspace seal"):
        seal_legacy_writes(engine, year, receipt["revision"], receipt["digest"], "other-actor")
    with Session(engine) as session:
        assert reconstruct(session, year, receipt["revision"]) == receipt
    edited = apply_change(
        engine,
        year,
        receipt["revision"],
        receipt["digest"],
        "synthetic-actor",
        "edit",
        Change(
            "update", receipt["document"]["identities"][f"legacy-note:{note}"], title="Draft only"
        ),
    )
    assert edited["revision"] == receipt["revision"] + 1
    assert _seal(engine, year, receipt) == seal
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT title FROM note_definitions WHERE id=:id"), {"id": note})
            == "Unsealed"
        )


def test_raw_update_delete_replace_and_old_new_ownership(identity_engine):
    engine = identity_engine
    year, note, row, company, receipt = _setup(engine)
    with Session(engine) as session:
        other = FiscalYear(company_id=company, year=1405)
        session.add(other)
        session.flush()
        other_note = _note(session, other, "2", "Other synthetic", "BS", "Assets")
        other_row = _row(session, other_note, 0, "Other", "1")
        other_year, other_note_id, other_row_id = other.id, other_note.id, other_row.id
        session.commit()
    _seal(engine, year, receipt)
    statements = [
        (
            "UPDATE note_definitions SET year_id=:other WHERE id=:id",
            {"id": note, "other": other_year},
        ),
        (
            "UPDATE note_definitions SET year_id=:year WHERE id=:id",
            {"id": other_note_id, "year": year},
        ),
        ("UPDATE note_rows SET note_id=:other WHERE id=:id", {"id": row, "other": other_note_id}),
        ("UPDATE note_rows SET note_id=:note WHERE id=:id", {"id": other_row_id, "note": note}),
        ("UPDATE companies SET name=name WHERE id=:id", {"id": company}),
        ("UPDATE fiscal_years SET year=year WHERE id=:id", {"id": year}),
        ("DELETE FROM note_rows WHERE id=:id", {"id": row}),
        ("DELETE FROM note_definitions WHERE id=:id", {"id": note}),
        ("UPDATE workspace_seals SET revision=revision WHERE year_id=:id", {"id": year}),
        ("DELETE FROM workspace_seals WHERE year_id=:id", {"id": year}),
        ("DELETE FROM workspace_writer_barrier", {}),
    ]
    for sql, values in statements:
        with pytest.raises(DBAPIError), engine.begin() as conn:
            conn.execute(text(sql), values)
    if engine.dialect.name == "sqlite":
        with pytest.raises(DBAPIError, match="legacy writes sealed"), engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT OR REPLACE INTO note_definitions "
                    "(id,year_id,note_number,title,version,configuration_json,created_at,updated_at) "
                    "SELECT id,:other,note_number,title,version,configuration_json,created_at,updated_at "
                    "FROM note_definitions WHERE id=:id"
                ),
                {"id": note, "other": other_year},
            )
    else:
        with pytest.raises(DBAPIError, match="legacy writes sealed"), engine.begin() as conn:
            conn.execute(text("TRUNCATE note_rows"))
        with pytest.raises(DBAPIError), engine.begin() as conn:
            conn.execute(text("TRUNCATE workspace_seals"))
    # Unrelated years (and authentication) remain writable.
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE note_definitions SET title='Still writable' WHERE id=:id"),
            {"id": other_note_id},
        )


def test_seal_stale_and_late_failure_are_atomic(identity_engine):
    from sqlalchemy import event

    engine = identity_engine
    year, note, _, _, receipt = _setup(engine)
    with engine.begin() as conn:
        conn.execute(text("UPDATE note_definitions SET title='Changed' WHERE id=:id"), {"id": note})
    with pytest.raises(WorkspaceSealedError, match="live source changed"):
        _seal(engine, year, receipt)
    receipt = capture(engine, year)

    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO workspace_seals"):
            raise RuntimeError("synthetic late seal failure")

    event.listen(engine, "after_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="late seal failure"):
            _seal(engine, year, receipt)
    finally:
        event.remove(engine, "after_cursor_execute", fail)
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT COUNT(*) FROM workspace_seals")) == 0
    _seal(engine, year, receipt)


def test_source_refuses_before_external_put_and_keeps_shared_bytes(identity_engine, tmp_path):
    engine = identity_engine
    year, _, _, _, receipt = _setup(engine)
    store = SourceStore(tmp_path / "store")
    existing = store.put(b"synthetic shared bytes")
    before = sorted(p.relative_to(store.root) for p in store.root.rglob("*"))
    _seal(engine, year, receipt)
    with Session(engine) as session, pytest.raises(WorkspaceSealedError):
        register_source_document(
            session,
            year_id=year,
            filename="synthetic.csv",
            document_type="general_ledger",
            content=b"synthetic rejected bytes",
            store=store,
        )
    assert sorted(p.relative_to(store.root) for p in store.root.rglob("*")) == before
    assert store.get(existing.sha256) == b"synthetic shared bytes"


def test_writer_first_seal_detects_committed_drift(identity_engine):
    engine = identity_engine
    year, note, _, _, receipt = _setup(engine)
    writer_ready, release = Event(), Event()

    def writer():
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE note_definitions SET title='Won before seal' WHERE id=:id"),
                {"id": note},
            )
            writer_ready.set()
            assert release.wait(10)

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(writer)
        assert writer_ready.wait(10)
        sealing = pool.submit(_seal, engine, year, receipt)
        release.set()
        future.result(15)
        with pytest.raises(WorkspaceSealedError, match="live source changed"):
            sealing.result(15)
    _seal(engine, year, capture(engine, year))


def test_postgres_old_repeatable_read_cannot_miss_seal(identity_engine):
    engine = identity_engine
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL MVCC isolation contract; SQLite serializes writers")
    year, note, _, _, receipt = _setup(engine)
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as old:
        tx = old.begin()
        old.execute(text("SELECT COUNT(*) FROM workspace_seals"))
        _seal(engine, year, receipt)
        with pytest.raises(DBAPIError, match="could not serialize"):
            old.execute(
                text("UPDATE note_definitions SET title='Invisible seal bypass' WHERE id=:id"),
                {"id": note},
            )
        tx.rollback()


def test_every_source_table_raw_dml_is_fenced(identity_engine, tmp_path):
    from datetime import UTC, datetime, timedelta

    from aram_backend.database import Base
    from aram_backend.models import (
        AccountVersion,
        FinancialStatement,
        LedgerBalance,
        LedgerSourcePreview,
        LedgerSourceReceipt,
        LedgerSourceVersion,
        ManualInput,
        MappingRule,
        ReopenRequest,
        StatementLine,
        StatementType,
    )
    from aram_backend.workspace_fence import OWNERS, TABLES

    engine = identity_engine
    year, note, _, _, _ = _setup(engine)
    with Session(engine) as session:
        source = register_source_document(
            session,
            year_id=year,
            filename="all-writers.csv",
            document_type="general_ledger",
            content=b"synthetic all-writers bytes",
            store=SourceStore(tmp_path / "all-writers"),
        )
        session.add_all(
            [
                AccountVersion(year_id=year, account_code="synthetic", account_name="Synthetic"),
                ManualInput(
                    year_id=year,
                    key="synthetic",
                    value_text="Synthetic",
                    reason="Test",
                    evidence="Synthetic",
                ),
                MappingRule(
                    year_id=year,
                    rule_key="synthetic",
                    account_code="synthetic",
                    target_note_id=note,
                    mapping_type="closing",
                ),
                ReopenRequest(year_id=year, reason="Synthetic"),
            ]
        )
        statement = FinancialStatement(year_id=year, statement_type=StatementType.BALANCE_SHEET)
        session.add(statement)
        session.flush()
        session.add(
            StatementLine(
                statement_id=statement.id, line_order=0, line_label="Synthetic", target_note_id=note
            )
        )
        assert source.source_file_hash
        from aram_backend.services.mapping_source import (
            confirm_mapping_source,
            preview_mapping_source,
        )
        from aram_backend.services.users import create_user
        from test_mapping_source_api import mapping_bytes

        user = create_user(session, username="fence-mapping", password="synthetic-fence-password")
        content = mapping_bytes()
        preview = preview_mapping_source(
            session, year_id=year, user=user, filename="mapping_1404.xlsx", content=content
        )
        mapping_receipt = confirm_mapping_source(
            session,
            year_id=year,
            user=user,
            preview_id=preview["preview_id"],
            file_sha256=preview["file_sha256"],
            request_key="fence-test",
            filename="mapping_1404.xlsx",
            content=content,
            store=SourceStore(tmp_path / "all-writers"),
        )
        mapping_version_id = int(mapping_receipt["mapping_version_id"])
        ledger_version = LedgerSourceVersion(
            year_id=year,
            source_document_id=source.id,
            mapping_version_id=mapping_version_id,
            file_hash=source.source_file_hash,
            filename="all-writers.csv",
            version=1,
            row_count=1,
            created_by=user.username,
        )
        session.add(ledger_version)
        session.flush()
        preview = LedgerSourcePreview(
            preview_id="00000000-0000-4000-8000-000000000001",
            year_id=year,
            user_id=user.id,
            mapping_version_id=mapping_version_id,
            file_hash=source.source_file_hash,
            filename="all-writers.csv",
            preview_json={"can_confirm": True},
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
            confirmed_version_id=ledger_version.id,
        )
        session.add(preview)
        session.add(
            LedgerSourceReceipt(
                year_id=year,
                user_id=user.id,
                preview_id=preview.preview_id,
                ledger_source_version_id=ledger_version.id,
                file_hash=source.source_file_hash,
                request_key="fence-ledger",
            )
        )
        session.add(
            LedgerBalance(
                year_id=year,
                source_document_id=source.id,
                ledger_source_version_id=ledger_version.id,
                source_sheet="Source",
                source_row=3,
                import_version=1,
                account_full_code="148348",
                general_code="14",
                subsidiary_code="8348",
                account_name="Synthetic ledger",
                opening=0,
                debit=0,
                credit=0,
                closing=0,
            )
        )
        session.commit()
    receipt = capture(engine, year)
    _seal(engine, year, receipt)
    year_tables = {
        t.name
        for t in Base.metadata.tables.values()
        if "year_id" in t.c and not t.name.startswith("workspace_") and t.name != "audit_entries"
    }
    assert year_tables <= OWNERS.keys(), "new year-owned source table needs a fence decision"
    for table in TABLES:
        metadata = Base.metadata.tables[table]
        columns = ",".join(f'"{c.name}"' for c in metadata.columns)
        pk = next(iter(metadata.primary_key.columns)).name
        for sql in (
            f'UPDATE {table} SET "{pk}"="{pk}"',
            f"DELETE FROM {table}",
            f"INSERT INTO {table} ({columns}) SELECT {columns} FROM {table}",
        ):
            if table in {"ledger_source_versions", "ledger_source_receipts"}:
                expected = "ledger source records are immutable|legacy writes sealed"
            elif table == "ledger_source_previews":
                expected = "ledger source preview is immutable except confirmation|legacy writes sealed"
            else:
                expected = "legacy writes sealed"
            with pytest.raises(DBAPIError, match=expected), engine.begin() as conn:
                conn.execute(text(sql))
    from aram_backend.services.schema import require_triggers

    require_triggers(engine)


def test_seal_first_waiting_writer_refuses(identity_engine):
    from sqlalchemy import event

    engine = identity_engine
    year, note, _, _, receipt = _setup(engine)
    inserted, release = Event(), Event()

    def hold(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO workspace_seals"):
            inserted.set()
            assert release.wait(10)

    def writer():
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE note_definitions SET title='Must refuse' WHERE id=:id"), {"id": note}
            )

    event.listen(engine, "after_cursor_execute", hold)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            sealing = pool.submit(_seal, engine, year, receipt)
            assert inserted.wait(10)
            writing = pool.submit(writer)
            release.set()
            sealing.result(15)
            with pytest.raises(DBAPIError, match="legacy writes sealed"):
                writing.result(15)
    finally:
        release.set()
        event.remove(engine, "after_cursor_execute", hold)


def test_source_bytes_late_rollback_and_retry_policy(identity_engine, tmp_path):
    """Failed registration may leave immutable CAS bytes, never DB ownership.

    Bytes are deliberately not deleted: another transaction/year may share them.
    Identical retry reuses hash/path; invalid legacy seal must not start a put.
    This is an explicit orphan policy, NOT atomic external transaction support.
    """
    engine = identity_engine
    year, _, _, _, _ = _setup(engine)
    store = SourceStore(tmp_path / "retry-store")
    args = dict(
        year_id=year,
        filename="retry.csv",
        document_type="general_ledger",
        content=b"synthetic orphan retry",
        store=store,
    )
    with Session(engine) as session:
        first = register_source_document(session, **args)
        digest = first.source_file_hash
        session.rollback()
    from sqlalchemy import select

    from aram_backend.models import SourceDocument, SourceFile

    with Session(engine) as session:
        assert session.get(SourceFile, digest) is None
        assert (
            session.scalar(select(SourceDocument).where(SourceDocument.source_file_hash == digest))
            is None
        )
        assert store.get(digest) == args["content"]
        retried = register_source_document(session, **args)
        session.commit()
        saved_id = retried.id
    with Session(engine) as session:
        identical = register_source_document(session, **args)
        assert identical.id == saved_id
        assert identical.source_file_hash == digest
        session.commit()
    assert len([p for p in store.root.rglob("*") if p.is_file()]) == 1


def test_migration_empty_roundtrip_and_populated_refusal(identity_engine):
    from alembic import command

    from aram_backend.services.schema import alembic_config, upgrade_to_head

    engine = identity_engine
    url = engine.url.render_as_string(hide_password=False).replace("%3D", "=")
    command.downgrade(alembic_config(url), "20261203_18")
    upgrade_to_head(url)
    year, _, _, _, receipt = _setup(engine)
    _seal(engine, year, receipt)
    with pytest.raises(RuntimeError, match="workspace seals exist"):
        command.downgrade(alembic_config(url), "20261203_18")
    assert _seal(engine, year, receipt)["digest"] == receipt["digest"]


def test_http_conflict_is_persian_and_narrow(api_client):
    import sqlite3

    from fastapi import Request
    from sqlalchemy.exc import IntegrityError

    from aram_backend.main import _workspace_database_handler, _workspace_sealed_handler
    from aram_backend.workspace_fence import MESSAGE

    request = Request({"type": "http", "method": "POST", "path": "/"})
    response = _workspace_database_handler(
        request,
        IntegrityError("private sql", {"private": "values"}, sqlite3.IntegrityError(MESSAGE)),
    )
    assert response.status_code == 409
    assert b"private" not in response.body
    assert b"workspace_legacy_sealed" in response.body
    assert _workspace_sealed_handler(request, WorkspaceSealedError(MESSAGE)).status_code == 409
    unrelated = IntegrityError(
        "private sql", {}, sqlite3.IntegrityError("UNIQUE constraint failed")
    )
    with pytest.raises(IntegrityError):
        _workspace_database_handler(request, unrelated)


def test_actual_authenticated_legacy_api_refuses_sealed_year(api_client):
    from aram_backend.database import get_session
    from aram_backend.main import app

    company = api_client.post(
        "/api/v1/companies",
        json={"code": "SYNTHETIC-FENCE", "name": "Synthetic fence", "year": 1404},
    ).json()
    year = company["year_id"]
    created = api_client.post(
        f"/api/v1/years/{year}/notes",
        json={
            "note_number": "8",
            "title": "Synthetic before",
            "statement": "BS",
            "section": "Assets",
        },
    )
    assert created.status_code == 200
    note = created.json()["note_id"]
    generator = app.dependency_overrides[get_session]()
    session = next(generator)
    engine = session.get_bind()
    generator.close()
    _seal(engine, year, capture(engine, year))
    paths = [
        (
            "post",
            f"/api/v1/years/{year}/notes",
            {"note_number": "9", "title": "Refuse", "statement": "BS", "section": "Assets"},
        ),
        ("put", f"/api/v1/years/{year}/notes/{note}", {"title": "Refuse"}),
    ]
    for method, path, body in paths:
        response = getattr(api_client, method)(path, json=body)
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "workspace_legacy_sealed"
        assert "ویرایش" in response.json()["detail"]
    remaining = api_client.get(f"/api/v1/years/{year}/notes").json()
    assert remaining["notes"][0]["title"] == "Synthetic before"


def test_sqlite_natural_key_replace_cannot_remove_sealed_owner(identity_engine):
    engine = identity_engine
    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite REPLACE unique-conflict deletion contract")
    year, _, _, company, receipt = _setup(engine)
    _seal(engine, year, receipt)
    # Raw clients can have FK/recursive triggers OFF. Protection must inspect
    # natural unique keys, not merely rely on a child FK or delete triggers.
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql("PRAGMA recursive_triggers=OFF")
        conn.commit()
        for table, owner, values in (
            ("companies", company, "id + 1000, code, name, created_at, updated_at"),
            ("fiscal_years", year, "id + 1000, company_id, year, status, created_at, updated_at"),
        ):
            with pytest.raises(DBAPIError, match="legacy writes sealed"):
                conn.execute(
                    text(
                        f"INSERT OR REPLACE INTO {table} SELECT {values} FROM {table} WHERE id=:id"
                    ),
                    {"id": owner},
                )
            conn.rollback()
        assert (
            conn.scalar(text("SELECT COUNT(*) FROM fiscal_years WHERE id=:id"), {"id": year}) == 1
        )
        conn.commit()
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def test_sqlite_update_replace_cannot_remove_sealed_conflicting_incumbent(identity_engine):
    from aram_backend.models import Company

    engine = identity_engine
    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite UPDATE OR REPLACE conflict deletion contract")
    year, _, _, company, receipt = _setup(engine)
    with Session(engine) as session:
        other_company = Company(code="SYNTHETIC-OTHER", name="Synthetic other")
        session.add(other_company)
        session.flush()
        other_year = FiscalYear(company_id=other_company.id, year=1405)
        session.add(other_year)
        session.flush()
        other_company_id, other_year_id = other_company.id, other_year.id
        session.commit()
    _seal(engine, year, receipt)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql("PRAGMA recursive_triggers=OFF")
        conn.commit()
        for sql, args in (
            (
                "UPDATE OR REPLACE companies SET code=(SELECT code FROM companies WHERE id=:sealed) WHERE id=:other",
                {"sealed": company, "other": other_company_id},
            ),
            (
                "UPDATE OR REPLACE fiscal_years SET company_id=:company, year=1404 WHERE id=:other",
                {"company": company, "other": other_year_id},
            ),
        ):
            with pytest.raises(DBAPIError, match="legacy writes sealed"):
                conn.execute(text(sql), args)
            conn.rollback()
        assert conn.scalar(text("SELECT COUNT(*) FROM companies")) == 2
        assert conn.scalar(text("SELECT COUNT(*) FROM fiscal_years")) == 2
        conn.commit()
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
