"""R4 (booklet 2.1): Alembic-only production schema path + backup restore flow.

Proves the desktop init and the backup-restore flow go through
``alembic upgrade head`` (never ``create_all`` in production), that fresh,
versioned, and legacy ``create_all`` databases all converge to head with the
full D-07 trigger set, and that a restored backup is migrated + trigger-checked
before it is reported ready (ADR-035).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from aram_backend.database import Base, build_engine, ensure_triggers
from aram_backend.db_triggers import expected_trigger_names, installed_trigger_names
from aram_backend.desktop import initialize_database
from aram_backend.services.backup import BackupError, create_backup, restore_backup
from aram_backend.services.schema import (
    SchemaError,
    alembic_config,
    current_revision,
    migrations_dir,
    missing_triggers,
    require_triggers,
    upgrade_to_head,
)
from conftest import make_user

HEAD = "20261230_17"


def _inspect(path: Path) -> dict:
    conn = sqlite3.connect(str(path))
    try:
        try:
            version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        except sqlite3.OperationalError:
            version = None
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        lb_cols = {r[1] for r in conn.execute("PRAGMA table_info(ledger_balances)")}
        user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
        triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        rows = conn.execute("SELECT COUNT(*) FROM ledger_balances").fetchone()[0]
    finally:
        conn.close()
    return {
        "version": version,
        "tables": tables,
        "lb_cols": lb_cols,
        "user_cols": user_cols,
        "triggers": triggers,
        "rows": rows,
    }


def _legacy_create_all(path: Path) -> None:
    """Simulate a pre-Alembic desktop install: create_all, no alembic_version."""
    engine = build_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    engine.dispose()


# ----------------------------------------------------------- schema service


def test_migrations_dir_exists_and_has_versions():
    d = migrations_dir()
    assert d.is_dir()
    assert (d / "versions").is_dir()
    assert (d / "env.py").exists()


def test_alembic_config_targets_the_named_url(tmp_path):
    url = f"sqlite:///{tmp_path / 'x.db'}"
    cfg = alembic_config(url)
    assert cfg.attributes["database_url"] == url
    assert cfg.get_main_option("script_location") == str(migrations_dir())


def test_current_revision_none_on_unversioned(tmp_path):
    path = tmp_path / "legacy.db"
    _legacy_create_all(path)
    assert current_revision(f"sqlite:///{path}") is None


def test_upgrade_to_head_on_fresh_db(tmp_path):
    url = f"sqlite:///{tmp_path / 'fresh.db'}"
    assert upgrade_to_head(url) == HEAD
    info = _inspect(tmp_path / "fresh.db")
    assert info["version"] == HEAD
    assert "auth_sessions" in info["tables"]
    assert "source_note" in info["lb_cols"]
    assert "source_extensions_json" in info["lb_cols"]
    assert {
        "ledger_source_version_id",
        "mapping_source_entry_id",
        "mapping_status",
        "mapping_candidate_entry_ids_json",
        "period_turnover",
        "source_columns_json",
        "source_formulas_json",
    } <= info["lb_cols"]
    assert {
        "ledger_source_versions",
        "ledger_source_previews",
        "ledger_source_receipts",
    } <= info["tables"]


# ----------------------------------------------------------- desktop init (R4)


def test_ledger_source_year_foreign_keys_restrict_deletion(tmp_path):
    """New immutable source tables follow the YearOwnedMixin RESTRICT contract."""
    url = f"sqlite:///{tmp_path / 'ledger-source-fks.db'}"
    upgrade_to_head(url)
    conn = sqlite3.connect(tmp_path / "ledger-source-fks.db")
    try:
        for table in (
            "ledger_source_versions",
            "ledger_source_previews",
            "ledger_source_receipts",
        ):
            foreign_keys = conn.execute(f"PRAGMA foreign_key_list({table})").fetchall()
            year_fk = [
                row
                for row in foreign_keys
                if row[2] == "fiscal_years" and row[3] == "year_id"
            ]
            assert len(year_fk) == 1, table
            assert year_fk[0][6].upper() == "RESTRICT", (table, year_fk[0][6])
    finally:
        conn.close()


def test_ledger_source_migration_empty_downgrade_roundtrip(tmp_path):
    from alembic import command

    url = f"sqlite:///{tmp_path / 'ledger-source-empty-roundtrip.db'}"
    assert upgrade_to_head(url) == HEAD
    command.downgrade(alembic_config(url), "20261221_14")
    assert current_revision(url) == "20261221_14"
    assert upgrade_to_head(url) == HEAD


def test_ledger_source_migration_refuses_populated_downgrade(tmp_path):
    from alembic import command

    path = tmp_path / "ledger-source-populated.db"
    url = f"sqlite:///{path}"
    assert upgrade_to_head(url) == HEAD
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute(
            """
            INSERT INTO ledger_source_versions (
                year_id, source_document_id, mapping_version_id, file_hash,
                filename, version, created_by, row_count, comparative_row_count,
                skipped_row_count, matched_count, ambiguous_count, unmatched_count,
                incomplete_count, extension_cell_count, formula_cell_count, created_at, updated_at
            ) VALUES (
                1, 1, 1, ?, 'source_1404.xlsx', 1, 'migration-test',
                1, 0, 0, 1, 0, 0, 0, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            """,
            ("a" * 64,),
        )
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(RuntimeError, match="cannot downgrade ledger-source import schema"):
        command.downgrade(alembic_config(url), "20261221_15")
    assert current_revision(url) == HEAD


def test_source_extensions_migration_refuses_populated_downgrade(tmp_path):
    from alembic import command

    from aram_backend.models import Company, FiscalYear, LedgerBalance, SourceDocument

    path = tmp_path / "source-extensions-populated.db"
    url = f"sqlite:///{path}"
    assert upgrade_to_head(url) == HEAD
    engine = build_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with factory() as session:
            company = Company(code="EXT-DOWNGRADE", name="Source extension downgrade")
            session.add(company)
            session.flush()
            year = FiscalYear(company_id=company.id, year=1404)
            session.add(year)
            session.flush()
            document = SourceDocument(
                year_id=year.id,
                filename="source_1404.xlsx",
                file_hash="a" * 64,
                document_type="general_ledger",
            )
            session.add(document)
            session.flush()
            session.add(
                LedgerBalance(
                    year_id=year.id,
                    source_document_id=document.id,
                    source_sheet="Source",
                    source_row=3,
                    import_version=1,
                    account_full_code="008161",
                    account_name="Account",
                    opening=0,
                    debit=0,
                    credit=0,
                    closing=0,
                    source_extensions_json=[
                        {"column": "AA", "value": "retained", "formula": None}
                    ],
                )
            )
            session.commit()
    finally:
        engine.dispose()

    with pytest.raises(RuntimeError, match="cannot downgrade source-extension schema"):
        command.downgrade(alembic_config(url), "20261221_14")

    info = _inspect(path)
    assert info["lb_cols"] >= {"source_extensions_json"}
    conn = sqlite3.connect(path)
    try:
        stored = conn.execute(
            "SELECT source_extensions_json FROM ledger_balances"
        ).fetchone()[0]
        assert "retained" in stored
    finally:
        conn.close()


def test_initialize_database_uses_alembic_not_create_all(tmp_path):
    data_dir = tmp_path / "aram-data"
    initialize_database(data_dir)
    info = _inspect(data_dir / "aram.db")
    # The production path now stamps an Alembic version (create_all never did).
    assert info["version"] == HEAD
    assert (data_dir / "source_store").is_dir()
    assert expected_trigger_names() <= info["triggers"]


def test_initialize_database_is_idempotent(tmp_path):
    data_dir = tmp_path / "aram-data"
    initialize_database(data_dir)
    initialize_database(data_dir)
    assert _inspect(data_dir / "aram.db")["version"] == HEAD


def test_initialize_database_migrates_legacy_full_schema(tmp_path):
    """A legacy create_all install (current schema, no version) converges to head."""
    data_dir = tmp_path / "aram-data"
    data_dir.mkdir()
    _legacy_create_all(data_dir / "aram.db")
    assert _inspect(data_dir / "aram.db")["version"] is None
    initialize_database(data_dir)
    info = _inspect(data_dir / "aram.db")
    assert info["version"] == HEAD
    assert expected_trigger_names() <= info["triggers"]


def test_initialize_database_migrates_legacy_v100_era(tmp_path):
    """A v1.0.0-era install (no auth_sessions/source_note/password_rounds) is upgraded."""
    data_dir = tmp_path / "aram-data"
    data_dir.mkdir()
    db = data_dir / "aram.db"
    _legacy_create_all(db)
    conn = sqlite3.connect(str(db))
    conn.execute("DROP TABLE auth_sessions")
    conn.execute("ALTER TABLE ledger_balances RENAME TO lb_old")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(lb_old)") if r[1] != "source_note"]
    conn.execute(f"CREATE TABLE ledger_balances AS SELECT {','.join(cols)} FROM lb_old")
    conn.execute("DROP TABLE lb_old")
    for col in ("password_rounds", "failed_login_count", "locked_until"):
        conn.execute(f"ALTER TABLE users DROP COLUMN {col}")
    conn.commit()
    conn.close()
    before = _inspect(db)
    assert "auth_sessions" not in before["tables"]
    assert "source_note" not in before["lb_cols"]

    initialize_database(data_dir)
    after = _inspect(db)
    assert after["version"] == HEAD
    assert "auth_sessions" in after["tables"]
    assert "source_note" in after["lb_cols"]
    assert "password_rounds" in after["user_cols"]
    assert expected_trigger_names() <= after["triggers"]


def test_initialize_database_upgrades_stamp_08_to_09(tmp_path):
    """A DB stamped at 08 (source_note absent) is upgraded to 09 by init."""
    data_dir = tmp_path / "aram-data"
    data_dir.mkdir()
    db = data_dir / "aram.db"
    url = f"sqlite:///{db}"
    # Build at head, then rewind the stamp to 08 and drop source_note to mimic 08.
    upgrade_to_head(url)
    engine = build_engine(url)
    Base.metadata.create_all(engine)  # ensure all tables (no-op at head)
    ensure_triggers(engine)
    engine.dispose()
    conn = sqlite3.connect(str(db))
    conn.execute("UPDATE alembic_version SET version_num='20261204_08'")
    conn.execute("ALTER TABLE ledger_balances RENAME TO lb_old")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(lb_old)") if r[1] != "source_note"]
    conn.execute(f"CREATE TABLE ledger_balances AS SELECT {','.join(cols)} FROM lb_old")
    conn.execute("DROP TABLE lb_old")
    conn.commit()
    conn.close()

    initialize_database(data_dir)
    after = _inspect(db)
    assert after["version"] == HEAD
    assert "source_note" in after["lb_cols"]


# ----------------------------------------------------------- trigger check


def test_require_triggers_passes_on_complete_set(tmp_path):
    url = f"sqlite:///{tmp_path / 't.db'}"
    upgrade_to_head(url)
    engine = build_engine(url)
    ensure_triggers(engine)
    try:
        assert missing_triggers(engine) == frozenset()
        require_triggers(engine)  # must not raise
        assert expected_trigger_names() <= installed_trigger_names(engine)
    finally:
        engine.dispose()


def test_require_triggers_fails_when_one_is_missing(tmp_path):
    url = f"sqlite:///{tmp_path / 't.db'}"
    upgrade_to_head(url)
    engine = build_engine(url)
    ensure_triggers(engine)
    with engine.begin() as conn:
        from sqlalchemy import text

        conn.execute(text("DROP TRIGGER aram_audit_update"))
    try:
        assert "aram_audit_update" in missing_triggers(engine)
        with pytest.raises(SchemaError, match="aram_audit_update"):
            require_triggers(engine)
    finally:
        engine.dispose()


# ----------------------------------------------------------- backup restore (R4)


def _make_backup(tmp_path: Path) -> Path:
    """Create a real backup of a small populated DB inside the allowed root."""
    store = tmp_path / "store"
    store.mkdir()
    db = tmp_path / "live.db"
    url = f"sqlite:///{db}"
    upgrade_to_head(url)
    engine = build_engine(url)
    ensure_triggers(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        backup_dir = tmp_path / "bk"
        create_backup(session, backup_dir, store_root=store)
    engine.dispose()
    return backup_dir


def test_restore_backup_migrates_and_checks_triggers(tmp_path):
    backup_dir = _make_backup(tmp_path)
    target = tmp_path / "restored"
    report = restore_backup(backup_dir, data_dir=target, store_root=tmp_path / "store")
    assert report["valid"] is True
    assert report["schema_revision"] == HEAD
    assert report["triggers_ok"] is True
    info = _inspect(target / "aram.db")
    assert info["version"] == HEAD
    assert expected_trigger_names() <= info["triggers"]
    assert (target / "source_store").is_dir()


def test_restore_backup_refuses_to_overwrite_existing_db(tmp_path):
    backup_dir = _make_backup(tmp_path)
    target = tmp_path / "restored"
    target.mkdir()
    (target / "aram.db").write_bytes(b"existing")
    with pytest.raises(BackupError, match="already exists"):
        restore_backup(backup_dir, data_dir=target, store_root=tmp_path / "store")


def test_restore_backup_rejects_corrupt_snapshot(tmp_path):
    backup_dir = _make_backup(tmp_path)
    # Tamper with the backed-up database so its hash no longer matches.
    (backup_dir / "aram.db").write_bytes(b"corrupt")
    with pytest.raises(BackupError, match="hash mismatch"):
        restore_backup(backup_dir, data_dir=tmp_path / "restored", store_root=tmp_path / "store")


def test_restore_backup_upgrades_a_stale_snapshot(tmp_path):
    """A backup whose DB is stamped at 08 is migrated to 09 on restore."""
    backup_dir = _make_backup(tmp_path)
    db = backup_dir / "aram.db"
    conn = sqlite3.connect(str(db))
    conn.execute("UPDATE alembic_version SET version_num='20261204_08'")
    conn.execute("ALTER TABLE ledger_balances RENAME TO lb_old")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(lb_old)") if r[1] != "source_note"]
    conn.execute(f"CREATE TABLE ledger_balances AS SELECT {','.join(cols)} FROM lb_old")
    conn.execute("DROP TABLE lb_old")
    conn.commit()
    conn.close()
    # Re-hash so verify_backup passes (the manifest must match the edited file).
    import hashlib
    import json

    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["database_sha256"] = digest
    (backup_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    report = restore_backup(backup_dir, data_dir=tmp_path / "restored", store_root=tmp_path / "store")
    assert report["schema_revision"] == HEAD
    assert "source_note" in _inspect(tmp_path / "restored" / "aram.db")["lb_cols"]


# ----------------------------------------------------------- restore API (R4)


def test_restore_api_admin_roundtrip(api_client, tmp_path):
    created = api_client.post("/api/v1/backup", json={"dest": "bk"})
    assert created.status_code == 200, created.text
    restored = api_client.post("/api/v1/backup/restore", json={"dest": "bk", "target": "restored"})
    assert restored.status_code == 200, restored.text
    body = restored.json()
    assert body["schema_revision"] == HEAD
    assert body["triggers_ok"] is True
    assert (tmp_path / "restored" / "aram.db").exists()


def test_restore_api_rejects_path_escape(api_client):
    api_client.post("/api/v1/backup", json={"dest": "bk"})
    escape = api_client.post(
        "/api/v1/backup/restore", json={"dest": "bk", "target": "../../etc"}
    )
    assert escape.status_code == 422


def test_restore_api_requires_admin(api_client):
    api_client.post("/api/v1/backup", json={"dest": "bk"})
    token = make_user(api_client, "prep", "preparer")
    api_client.headers.update({"Authorization": f"Bearer {token}"})
    denied = api_client.post("/api/v1/backup/restore", json={"dest": "bk", "target": "restored"})
    assert denied.status_code == 403


def test_restore_api_unauthenticated_is_401(anon_client):
    r = anon_client.post("/api/v1/backup/restore", json={"dest": "bk", "target": "restored"})
    assert r.status_code == 401


# ----------------------------------------------------------- production-path guard


def test_no_create_all_in_production_source():
    """The production path must not call create_all (R4); tests/migrations may."""
    src = Path(__file__).resolve().parents[1] / "src" / "aram_backend"
    offenders = []
    for py in src.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        if ".create_all(" in text:
            offenders.append(str(py.relative_to(src)))
    assert offenders == [], f"create_all still in production source: {offenders}"


def test_partial_transfer_migration_empty_downgrade_roundtrip(tmp_path):
    from alembic import command

    url = f"sqlite:///{tmp_path / 'partial-transfer-roundtrip.db'}"
    assert upgrade_to_head(url) == HEAD
    command.downgrade(alembic_config(url), "20261221_16")
    assert current_revision(url) == "20261221_16"
    assert upgrade_to_head(url) == HEAD


def test_partial_transfer_migration_refuses_populated_downgrade(tmp_path):
    from alembic import command

    path = tmp_path / "partial-transfer-populated.db"
    url = f"sqlite:///{path}"
    assert upgrade_to_head(url) == HEAD
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("DROP TRIGGER aram_validate_ledger_balance_transfers_insert")
        conn.execute(
            """
            INSERT INTO ledger_balance_transfers (
                year_id, ledger_source_version_id, ledger_balance_id,
                origin_mapping_entry_id, destination_mapping_entry_id, actor_user_id,
                amount_rial, origin_delta_rial, destination_delta_rial,
                request_key, reason, evidence, created_at, updated_at
            ) VALUES (
                1, 1, 1, 1, 2, 1, 300, 300, -300,
                'synthetic-transfer', 'synthetic reason', 'synthetic evidence',
                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(RuntimeError, match="cannot downgrade partial-transfer schema"):
        command.downgrade(alembic_config(url), "20261221_16")
    assert current_revision(url) == HEAD


def test_partial_transfer_table_has_restrict_foreign_keys(tmp_path):
    url = f"sqlite:///{tmp_path / 'partial-transfer-fks.db'}"
    assert upgrade_to_head(url) == HEAD
    conn = sqlite3.connect(tmp_path / "partial-transfer-fks.db")
    try:
        foreign_keys = conn.execute(
            "PRAGMA foreign_key_list(ledger_balance_transfers)"
        ).fetchall()
        references = {(row[2], row[3], row[6].upper()) for row in foreign_keys}
        assert ("fiscal_years", "year_id", "RESTRICT") in references
        assert ("ledger_source_versions", "ledger_source_version_id", "RESTRICT") in references
        assert ("ledger_balances", "ledger_balance_id", "RESTRICT") in references
        assert ("mapping_source_entries", "origin_mapping_entry_id", "RESTRICT") in references
        assert ("mapping_source_entries", "destination_mapping_entry_id", "RESTRICT") in references
        assert ("users", "actor_user_id", "RESTRICT") in references
    finally:
        conn.close()
