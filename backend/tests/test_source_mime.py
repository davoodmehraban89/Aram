"""PH1-SOURCE-MIME-01: actual app XLSX source upload on both DB engines."""

from hashlib import sha256

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.database import get_session
from aram_backend.main import app
from aram_backend.models import LedgerBalance, SourceDocument, SourceFile
from test_workspace_api import draft_client as draft_client
from test_workspace_identity import identity_engine as identity_engine


def test_app_downloaded_xlsx_mime_persists_exactly(draft_client: TestClient, monkeypatch, tmp_path):
    from aram_backend.config import Settings

    monkeypatch.setattr(
        "aram_backend.statement_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    created = draft_client.post(
        "/api/v1/companies",
        json={"code": "SYNTHETIC-MIME", "name": "Synthetic MIME regression", "year": 1404},
    )
    assert created.status_code == 200
    year = created.json()["year_id"]
    downloaded = draft_client.get(f"/api/v1/years/{year}/ledger-template?sample=true")
    assert downloaded.status_code == 200
    content = downloaded.content
    result = draft_client.post(
        f"/api/v1/years/{year}/ledger",
        data={"strict": "true"},
        files={"file": ("synthetic-mime.xlsx", content)},
    )
    assert result.status_code == 200, result.text
    generator = app.dependency_overrides[get_session]()
    db = next(generator)
    engine = db.get_bind()
    generator.close()
    with Session(engine) as fresh:
        source = fresh.scalar(select(SourceDocument).where(SourceDocument.year_id == year))
        assert source.file_hash == sha256(content).hexdigest()
        stored = fresh.get(SourceFile, source.source_file_hash)
        assert (
            stored.content_type
            == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        assert len(stored.content_type) == 65
        from pathlib import Path

        assert Path(stored.stored_path).read_bytes() == content
        assert (
            len(list(fresh.scalars(select(LedgerBalance).where(LedgerBalance.year_id == year))))
            == 4
        )


def test_populated_mime_upgrade_preserves_existing_metadata(identity_engine):
    from alembic import command
    from alembic.migration import MigrationContext
    from sqlalchemy import text

    from aram_backend.services.schema import alembic_config, upgrade_to_head

    engine = identity_engine
    url = engine.url.render_as_string(hide_password=False).replace("%3D", "=")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO source_files (sha256,size,content_type,stored_path,created_at,updated_at) VALUES (:hash,3,'text/csv','synthetic/old.csv',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
            ),
            {"hash": "a" * 64},
        )
    cfg = alembic_config(url)
    command.downgrade(cfg, "20261203_20")
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE source_files ALTER COLUMN content_type TYPE VARCHAR(64)")
            )
    with engine.connect() as connection:
        assert set(MigrationContext.configure(connection).get_current_heads()) == {
            "20261203_20",
            "20261221_13",
        }
    assert upgrade_to_head(url) == "20261221_16"
    assert upgrade_to_head(url) == "20261221_16"
    with Session(engine) as fresh:
        old = fresh.get(SourceFile, "a" * 64)
        assert (old.size, old.content_type, old.stored_path) == (3, "text/csv", "synthetic/old.csv")
    # Exercise the MIME downgrade itself after newer revisions have been removed.
    command.downgrade(cfg, "20261203_21")
    # A real long MIME must never be truncated to fit an unsafe downgrade.
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE source_files SET content_type=:mime WHERE sha256=:hash"),
            {
                "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "hash": "a" * 64,
            },
        )
    import pytest

    with pytest.raises(RuntimeError, match="long source MIME"):
        command.downgrade(cfg, "20261203_20")
    with engine.connect() as connection:
        assert set(MigrationContext.configure(connection).get_current_heads()) == {
            "20261203_21",
            "20261221_13",
        }
    with Session(engine) as fresh:
        assert fresh.get(SourceFile, "a" * 64).content_type.endswith(".sheet")
