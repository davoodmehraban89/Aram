"""PH1-01: independently reopen the DB after a real authenticated HTTP refusal."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.database import get_session
from aram_backend.main import app
from aram_backend.models import AuditEntry, FinancialStatement, FiscalYear, FiscalYearStatus
from aram_backend.services.audit import verify_chain
from aram_backend.services.manual_input import load_manual_input_fixtures
from test_approval_gate import _balanced
from test_official_fixtures import _fixture_doc


def test_fixture_refusal_survives_http_transaction(api_client):
    generator = app.dependency_overrides[get_session]()
    with next(generator) as db:
        year, _ = _balanced(db)
        load_manual_input_fixtures(
            db, year.id, _fixture_doc("1404")["inputs"], maker="maker", checker="checker"
        )
        db.commit()
        year_id = year.id
        engine = db.get_bind()
        versions = [
            (s.id, s.version)
            for s in db.scalars(
                select(FinancialStatement).where(FinancialStatement.year_id == year_id)
            )
        ]
    generator.close()
    for _ in range(2):
        response = api_client.post(f"/api/v1/years/{year_id}/approve")
        assert response.status_code == 422
        with Session(engine) as fresh:
            year = fresh.get(FiscalYear, year_id)
            assert year.status == FiscalYearStatus.DRAFT
            assert [
                (s.id, s.version)
                for s in fresh.scalars(
                    select(FinancialStatement).where(FinancialStatement.year_id == year_id)
                )
            ] == versions
            entries = fresh.scalars(
                select(AuditEntry).where(
                    AuditEntry.action == "approve", AuditEntry.year_id == year_id
                )
            ).all()
            assert len(entries) == _ + 1
            entry = entries[-1]
            assert entry.actor == "root"
            assert entry.payload_json["reason"] == "official_workbook_fixture_present"
            assert entry.payload_json["statement_versions"] == [
                {"id": sid, "version": version} for sid, version in versions
            ]
            assert not entry.payload_json["approved"]
            assert verify_chain(fresh)


def test_new_audit_payload_is_hash_bound_and_legacy_unknown_is_valid(session):
    from aram_backend.models import AuditEntry
    from aram_backend.services.audit import GENESIS_HASH, _chain_hash, _payload_hash, append_entry

    historical_hash = _payload_hash("legacy", "old", None, {"unknown": True})
    session.add(
        AuditEntry(
            action="legacy",
            actor="old",
            payload_hash=historical_hash,
            previous_hash=GENESIS_HASH,
            chain_hash=_chain_hash(GENESIS_HASH, historical_hash),
        )
    )
    session.flush()
    assert verify_chain(session)
    entry = append_entry(
        session, action="probe", payload={"reason": "synthetic"}, retain_payload=True
    )
    assert verify_chain(session)
    entry.payload_json = {"reason": "tampered"}
    with session.no_autoflush:
        assert not verify_chain(session)


def test_ordinary_approval_error_does_not_commit(api_client, monkeypatch):
    from aram_backend.services.approval import ApprovalError
    from aram_backend.services.audit import append_entry

    generator = app.dependency_overrides[get_session]()
    with next(generator) as db:
        year, _ = _balanced(db)
        db.commit()
        year_id, engine = year.id, db.get_bind()
    generator.close()

    def invalid(session, year_id, **kwargs):
        append_entry(session, action="must_rollback", year_id=year_id)
        raise ApprovalError("invalid state")

    monkeypatch.setattr("aram_backend.statement_api.approve_year", invalid)
    assert api_client.post(f"/api/v1/years/{year_id}/approve").status_code == 422
    with Session(engine) as fresh:
        assert fresh.scalar(select(AuditEntry).where(AuditEntry.action == "must_rollback")) is None
        assert fresh.get(FiscalYear, year_id).status == FiscalYearStatus.DRAFT
        assert verify_chain(fresh)


def test_audit_write_failure_does_not_change_state(api_client, monkeypatch):
    import pytest

    generator = app.dependency_overrides[get_session]()
    with next(generator) as db:
        year, _ = _balanced(db)
        load_manual_input_fixtures(
            db, year.id, _fixture_doc("1404")["inputs"], maker="maker", checker="checker"
        )
        db.commit()
        year_id, engine = year.id, db.get_bind()
    generator.close()

    def broken(*args, **kwargs):
        raise RuntimeError("synthetic audit storage failure")

    monkeypatch.setattr("aram_backend.services.approval.append_entry", broken)
    with pytest.raises(RuntimeError, match="storage failure"):
        api_client.post(f"/api/v1/years/{year_id}/approve")
    with Session(engine) as fresh:
        assert fresh.get(FiscalYear, year_id).status == FiscalYearStatus.DRAFT
        assert fresh.scalar(select(AuditEntry).where(AuditEntry.action == "approve")) is None
        assert verify_chain(fresh)


def test_audit_migration_preserves_historical_chain(tmp_path):
    from alembic import command
    from sqlalchemy import inspect

    from aram_backend.database import build_engine
    from aram_backend.services.audit import GENESIS_HASH, _chain_hash, _payload_hash
    from aram_backend.services.schema import alembic_config

    engine = build_engine(f"sqlite:///{tmp_path / 'migration.db'}")
    cfg = alembic_config(str(engine.url))
    command.upgrade(cfg, "20261205_12")
    digest = _payload_hash("legacy", "", None, {})
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO audit_entries (action,actor,payload_hash,previous_hash,chain_hash,created_at) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
            ("legacy", "", digest, GENESIS_HASH, _chain_hash(GENESIS_HASH, digest)),
        )
    command.upgrade(cfg, "head")
    with Session(engine) as db:
        entry = db.scalar(select(AuditEntry))
        assert entry.payload_json is None and entry.payload_hash == digest
        assert verify_chain(db)
    command.downgrade(cfg, "20261205_12")
    assert "payload_json" not in {c["name"] for c in inspect(engine).get_columns("audit_entries")}
    command.upgrade(cfg, "head")
    with Session(engine) as db:
        assert verify_chain(db)
    engine.dispose()
