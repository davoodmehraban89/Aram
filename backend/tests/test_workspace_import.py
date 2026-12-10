"""Authoritative adapter groundwork; atomic confirmation is not implemented yet."""

import pytest
from sqlalchemy.orm import Session

from aram_backend.models import FiscalYear, NoteDefinition
from aram_backend.services.workspace_import import read_import_snapshot
from test_workspace_editing import _graph_year
from test_workspace_identity import identity_engine as identity_engine


def test_authoritative_snapshot_preserves_retained_rows(identity_engine):
    engine = identity_engine
    year_id, _, receipt = _graph_year(engine)
    with Session(engine) as session:
        year = session.get(FiscalYear, year_id)
        result = read_import_snapshot(
            session,
            company_id=year.company_id,
            year_id=year_id,
            revision=receipt["revision"],
            digest=receipt["digest"],
        )
        assert len(result.notes) == 10
        assert len(result.rows) == 2
        exact = next(row for row in result.rows if row.expression == "9007199254740993")
        assert exact.binding.expression == exact.expression
        derived = next(row for row in result.rows if row.expression == 'note("8",0)+5')
        assert derived.binding.calls[0].target.row == exact.id
        assert result.source_fingerprint
        assert not session.new and not session.dirty and not session.deleted


def test_authoritative_snapshot_rejects_wrong_company_and_stale_source(identity_engine):
    engine = identity_engine
    year_id, old_eight, receipt = _graph_year(engine)
    with Session(engine) as session:
        year = session.get(FiscalYear, year_id)
        company_id = year.company_id
        with pytest.raises(ValueError, match="company/year"):
            read_import_snapshot(
                session,
                company_id=company_id + 1,
                year_id=year_id,
                revision=receipt["revision"],
                digest=receipt["digest"],
            )
    with Session(engine) as session:
        session.get(NoteDefinition, old_eight).title = "Synthetic changed source"
        session.commit()
    with Session(engine) as session:
        with pytest.raises(ValueError, match="live source changed"):
            read_import_snapshot(
                session,
                company_id=company_id,
                year_id=year_id,
                revision=receipt["revision"],
                digest=receipt["digest"],
            )


def _wire(engine, selected_year, receipt, sheets=None, **overrides):
    from aram_backend.services.workspace_workbook import write_workbook

    with Session(engine) as session:
        company = session.get(FiscalYear, selected_year).company_id
        snapshot = read_import_snapshot(
            session,
            company_id=company,
            year_id=selected_year,
            revision=receipt["revision"],
            digest=receipt["digest"],
        )
    period = (
        dict(
            contract_version="1.0",
            export_kind="current",
            company_id=str(company),
            year_id=str(selected_year),
            fiscal_year="1404",
            base_revision=str(receipt["revision"]),
            base_digest=receipt["digest"],
            source_fingerprint=snapshot.source_fingerprint,
            file_id="00000000-0000-4000-8000-000000000001",
            numbering_policy="preserve",
            ledger_mode="keep",
        )
        | overrides
    )
    return write_workbook(period, {key: tuple(value) for key, value in (sheets or {}).items()})


def _confirm(engine, year_id, content, store, key="import", actor="synthetic-server-actor"):
    from aram_backend.services.workspace_import import confirm_workbook

    with Session(engine) as session:
        company = session.get(FiscalYear, year_id).company_id
    return confirm_workbook(
        engine,
        company_id=company,
        year_id=year_id,
        content=content,
        actor=actor,
        request_key=key,
        store=store,
    )


def _additions():
    return {
        "Notes": [
            dict(
                op="add",
                note_id="temp:new",
                position="10",
                note_number="11",
                note_title="Synthetic imported",
                statement="BS",
                section="Assets",
            )
        ],
        "FormulaRows": [
            dict(
                op="add",
                row_id="temp:row",
                note_id="temp:new",
                row_order="0",
                label="Exact",
                formula_logic='acct("148348")+1',
            ),
            dict(
                op="add",
                row_id="temp:row2",
                note_id="temp:new",
                row_order="1",
                label="Derived",
                formula_logic="row(0)+5",
            ),
        ],
        "Mappings": [
            dict(
                op="add",
                mapping_id="temp:map",
                note_id="temp:new",
                account_code="148348",
                mapping_type="closing",
            )
        ],
    }


def _database_snapshot(engine):
    from sqlalchemy import select

    from aram_backend.database import Base

    with engine.connect() as connection:
        return {
            table.name: [
                tuple(str(value) for value in row)
                for row in connection.execute(select(table).order_by(*table.primary_key.columns))
            ]
            for table in Base.metadata.sorted_tables
        }


def test_confirm_all_sheets_stable_ids_history_replay_and_second_import(identity_engine, tmp_path):
    from hashlib import sha256

    from aram_backend.services.note_engine import evaluate_workspace_note
    from aram_backend.services.source_store import SourceStore
    from aram_backend.services.workspace_identity import reconstruct
    from aram_backend.services.workspace_import import WorkbookImportError

    engine = identity_engine
    year, _, before = _graph_year(engine)
    content = _wire(engine, year, before, _additions())
    store = SourceStore(tmp_path / "store")
    after = _confirm(engine, year, content, store)
    assert after["revision"] == 2
    payload = after["document"]["workbook"]
    new = next(n for n in payload["notes"] if n["title"] == "Synthetic imported")
    assert not new["id"].startswith("temp:")
    assert len(new["rows"]) == 2
    assert payload["ledger"] is None  # keep never imports/manufactures ledger rows
    assert store.get(sha256(content).hexdigest()) == content
    assert _confirm(engine, year, content, store) == after
    with Session(engine) as session:
        assert reconstruct(session, year, 1) == before
        assert evaluate_workspace_note(session, year, 2, new["id"])["rows"][1]["value"] == "106"
    next_file = _wire(engine, year, after)
    third = _confirm(engine, year, next_file, store, key="next")
    assert third["revision"] == 3
    assert third["document"]["workbook"]["notes"] == payload["notes"]
    assert _confirm(engine, year, content, store) == after  # lost response after head advanced
    with pytest.raises(WorkbookImportError, match="different content"):
        _confirm(engine, year, next_file, store)
    with pytest.raises(ValueError, match="stale"):
        _confirm(engine, year, content, store, key="new-key", actor="other-server-actor")


def test_replace_retains_raw_rows_coordinates_exact_sums_and_keep(identity_engine, tmp_path):
    from aram_backend.services.note_engine import evaluate_workspace_note
    from aram_backend.services.source_store import SourceStore

    engine = identity_engine
    year, _, before = _graph_year(engine)
    raw = dict(
        account_code="148348",
        general_code="14",
        subsidiary_code="8348",
        fiscal_year="1404",
        account_name="Synthetic raw",
        opening="0",
        debit="0",
        credit="0",
        closing="9007199254740993",
        detail2_code="0007",
        source_note="8",
        source_detail_note="1",
    )
    sheets = _additions() | {"Ledger": [raw, raw | {"closing": "7", "statement_balance": "0"}]}
    content = _wire(engine, year, before, sheets, ledger_mode="replace")
    store = SourceStore(tmp_path / "store")
    after = _confirm(engine, year, content, store)
    payload = after["document"]["workbook"]
    assert [r["row_number"] for r in payload["ledger"]] == [2, 3]
    assert payload["ledger"][0]["statement_balance"] is None
    assert payload["ledger"][1]["statement_balance"] == "0"
    assert payload["ledger"][0]["t2_code"] == "0007"
    new = next(n for n in payload["notes"] if n["title"] == "Synthetic imported")
    with Session(engine) as session:
        assert (
            evaluate_workspace_note(session, year, 2, new["id"])["rows"][0]["value"]
            == "9007199254741001"
        )
    third = _confirm(engine, year, _wire(engine, year, after), store, key="keep")
    assert third["document"]["workbook"]["ledger"] == payload["ledger"]
    assert third["document"]["workbook"]["ledger_origin"] == payload["ledger_origin"]


def test_late_receipt_failure_rolls_back_every_table_then_retry(identity_engine, tmp_path):
    from hashlib import sha256

    from sqlalchemy import event

    from aram_backend.services.source_store import SourceStore

    engine = identity_engine
    year, _, before = _graph_year(engine)
    content = _wire(engine, year, before, _additions())
    original = _database_snapshot(engine)
    store = SourceStore(tmp_path / "store")

    def fail_receipt(conn, cursor, statement, parameters, context, executemany):
        if statement.lower().startswith("insert into workspace_commands"):
            raise RuntimeError("synthetic late receipt failure")

    event.listen(engine, "before_cursor_execute", fail_receipt)
    try:
        with pytest.raises(RuntimeError, match="late receipt"):
            _confirm(engine, year, content, store)
    finally:
        event.remove(engine, "before_cursor_execute", fail_receipt)
    assert _database_snapshot(engine) == original
    # Recovery residue is not a source receipt; never delete a possibly shared hash.
    assert store.get(sha256(content).hexdigest()) == content
    assert _confirm(engine, year, content, store)["revision"] == 2


def test_store_failure_and_invalid_last_operation_publish_nothing(
    identity_engine, tmp_path, monkeypatch
):
    from aram_backend.services.source_store import SourceStore, SourceStoreError

    engine = identity_engine
    year, _, before = _graph_year(engine)
    store = SourceStore(tmp_path / "store")
    content = _wire(engine, year, before, _additions())
    original = _database_snapshot(engine)

    def fail_put(content):
        raise SourceStoreError("synthetic store failure")

    monkeypatch.setattr(store, "put", fail_put)
    with pytest.raises(SourceStoreError):
        _confirm(engine, year, content, store)
    assert _database_snapshot(engine) == original
    sheets = _additions()
    sheets["FormulaRows"][-1]["formula_logic"] = "row(99)"
    with pytest.raises(ValueError, match="workbook errors"):
        _confirm(engine, year, _wire(engine, year, before, sheets), store)
    assert _database_snapshot(engine) == original


@pytest.mark.parametrize("writer_first", [False, True])
def test_real_connections_source_import_race_both_commit_orders(
    identity_engine, tmp_path, monkeypatch, writer_first
):
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from threading import Event

    from sqlalchemy import event

    import aram_backend.services.workspace_import as module
    from aram_backend.models import WorkspaceHead
    from aram_backend.services.source_store import SourceStore
    from aram_backend.services.workspace_identity import reconstruct

    engine = identity_engine
    year, note_id, before = _graph_year(engine)
    content = _wire(engine, year, before, _additions())
    store = SourceStore(tmp_path / "store")
    held, release, attempted = Event(), Event(), Event()
    original_read = module.read_import_snapshot

    def paused_snapshot(*args, **kwargs):
        snapshot = original_read(*args, **kwargs)
        held.set()
        if not release.wait(15):
            raise RuntimeError("race test release timed out")
        return snapshot

    def writer():
        with Session(engine) as session:
            session.get(NoteDefinition, note_id).title = "Synthetic concurrent source"
            session.flush()
            if writer_first:
                held.set()
                if not release.wait(15):
                    raise RuntimeError("race test release timed out")
            session.commit()

    def observe(conn, cursor, statement, parameters, context, executemany):
        lowered = statement.lower()
        if writer_first and (lowered.startswith("lock table") or lowered == "begin immediate"):
            attempted.set()
        elif not writer_first and lowered.startswith("update note_definitions"):
            attempted.set()

    event.listen(engine, "before_cursor_execute", observe)
    if not writer_first:
        monkeypatch.setattr(module, "read_import_snapshot", paused_snapshot)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = (
                pool.submit(writer)
                if writer_first
                else pool.submit(_confirm, engine, year, content, store)
            )
            assert held.wait(10)
            second = (
                pool.submit(_confirm, engine, year, content, store)
                if writer_first
                else pool.submit(writer)
            )
            assert attempted.wait(10)
            try:
                with pytest.raises(TimeoutError):
                    second.result(timeout=0.15)
            finally:
                release.set()
            if writer_first:
                first.result(timeout=15)
                with pytest.raises(ValueError, match="live source changed"):
                    second.result(timeout=15)
            else:
                accepted = first.result(timeout=15)
                second.result(timeout=15)
                assert accepted["revision"] == 2
    finally:
        release.set()
        event.remove(engine, "before_cursor_execute", observe)
    # A fresh committed connection sees exactly the serialized outcome.
    with Session(engine) as session:
        assert session.get(NoteDefinition, note_id).title == "Synthetic concurrent source"
        assert session.get(WorkspaceHead, year).revision == (1 if writer_first else 2)
        assert reconstruct(session, year, 1) == before
        if not writer_first:
            assert reconstruct(session, year, 2) == accepted


@pytest.mark.parametrize("same_key", [False, True])
def test_two_real_import_connections_stale_or_exact_replay(
    identity_engine, tmp_path, monkeypatch, same_key
):
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from threading import Event

    from sqlalchemy import event

    import aram_backend.services.workspace_import as module
    from aram_backend.services.source_store import SourceStore

    engine = identity_engine
    year, _, before = _graph_year(engine)
    content = _wire(engine, year, before, _additions())
    held, release, attempting = Event(), Event(), Event()
    original_read = module.read_import_snapshot

    def pause(*args, **kwargs):
        snapshot = original_read(*args, **kwargs)
        held.set()
        if not release.wait(15):
            raise RuntimeError("race test timed out")
        return snapshot

    monkeypatch.setattr(module, "read_import_snapshot", pause)
    store = SourceStore(tmp_path / "store")

    def observe(conn, cursor, statement, parameters, context, executemany):
        if held.is_set() and (
            statement.lower().startswith("lock table") or statement.lower() == "begin immediate"
        ):
            attempting.set()

    event.listen(engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(_confirm, engine, year, content, store)
            assert held.wait(10)
            second = pool.submit(
                _confirm, engine, year, content, store, "import" if same_key else "other-key"
            )
            assert attempting.wait(10)
            try:
                with pytest.raises(TimeoutError):
                    second.result(timeout=0.15)
            finally:
                release.set()
            accepted = first.result(timeout=15)
            if same_key:
                assert second.result(timeout=15) == accepted
            else:
                with pytest.raises(ValueError, match="stale"):
                    second.result(timeout=15)
    finally:
        release.set()
        event.remove(engine, "before_cursor_execute", observe)


@pytest.mark.parametrize(
    "failure", ["company", "year", "digest", "header_company", "header_year", "status"]
)
def test_wrong_scope_digest_or_status_has_no_partial_writes(identity_engine, tmp_path, failure):
    from aram_backend.models import FiscalYearStatus
    from aram_backend.services.source_store import SourceStore
    from aram_backend.services.workspace_import import confirm_workbook

    engine = identity_engine
    year, _, before = _graph_year(engine)
    override = (
        {"base_digest": "c" * 64}
        if failure == "digest"
        else {"company_id": "99999"}
        if failure == "header_company"
        else {"year_id": "99999"}
        if failure == "header_year"
        else {}
    )
    content = _wire(engine, year, before, **override)
    with Session(engine) as session:
        company = session.get(FiscalYear, year).company_id
        if failure == "status":
            session.get(FiscalYear, year).status = FiscalYearStatus.APPROVED
            session.commit()
    initial = _database_snapshot(engine)
    with pytest.raises(ValueError):
        confirm_workbook(
            engine,
            company_id=company + 1 if failure == "company" else company,
            year_id=99999 if failure == "year" else year,
            content=content,
            actor="synthetic-server-actor",
            request_key="invalid",
            store=SourceStore(tmp_path / "store"),
        )
    assert _database_snapshot(engine) == initial


def test_obsolete_single_note_writer_cannot_discard_imported_graph(identity_engine, tmp_path):
    from aram_backend.domain.workspace_plan import Change
    from aram_backend.services.source_store import SourceStore
    from aram_backend.services.workspace_editing import apply_change
    from aram_backend.services.workspace_identity import capture

    engine = identity_engine
    year, _, before = _graph_year(engine)
    content = _wire(engine, year, before, _additions())
    after = _confirm(engine, year, content, SourceStore(tmp_path / "store"))
    initial = _database_snapshot(engine)
    note = after["document"]["workbook"]["notes"][0]["id"]
    with pytest.raises(ValueError, match="workbook editor"):
        apply_change(
            engine,
            year,
            after["revision"],
            after["digest"],
            "synthetic-server-actor",
            "old-command",
            Change("update", note, title="discard"),
        )
    assert _database_snapshot(engine) == initial
    assert capture(engine, year) == after


@pytest.mark.parametrize(
    "corruption", ["kind", "duplicate", "parent", "row_owner", "binding", "mapping", "source"]
)
def test_reconstruction_checks_full_retained_payload(identity_engine, tmp_path, corruption):
    from copy import deepcopy

    from aram_backend.services.source_store import SourceStore
    from aram_backend.services.workspace_import import validate_payload

    engine = identity_engine
    year, _, before = _graph_year(engine)
    after = _confirm(
        engine, year, _wire(engine, year, before, _additions()), SourceStore(tmp_path / "store")
    )
    payload = deepcopy(after["document"]["workbook"])
    if corruption == "kind":
        payload["notes"][0]["id"] = payload["rows"][0]["id"]
    elif corruption == "duplicate":
        payload["notes"].append(payload["notes"][0])
    elif corruption == "parent":
        payload["notes"][0]["parent"] = "foreign"
    elif corruption == "row_owner":
        next(n for n in payload["notes"] if n["rows"])["rows"] = []
    elif corruption == "binding":
        next(r for r in payload["rows"] if r["binding"]["calls"])["binding"]["calls"][0]["row"] = (
            "foreign"
        )
    elif corruption == "mapping":
        payload["mappings"][0]["account"] = "foreign"
    else:
        payload["upload"]["sha256"] = "c" * 64
    with Session(engine) as session, pytest.raises(ValueError):
        validate_payload(session, year, payload)
