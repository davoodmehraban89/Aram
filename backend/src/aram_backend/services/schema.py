"""Alembic-only production schema path (R4, booklet 2.1; ADR-035).

The desktop entrypoint and the backup-restore flow no longer call
``Base.metadata.create_all``: every schema change goes through Alembic so an
existing user database is *migrated* on update instead of being left behind
(the R4 defect — an old install would otherwise never receive migrations 08/09).

Migration ``20260820_01`` is itself ``create_all`` (checkfirst) and every later
migration is guarded (it checks table/column existence before acting), so
``alembic upgrade head`` converges a fresh, an already-versioned, AND a legacy
``create_all`` database to the same head. This was verified empirically on a
populated 131,280-row copy (08→09, rows + 28 triggers preserved) and on simulated
legacy installs (full-schema and v1.0.0-era, both → revision 09, 28 triggers).

Offline: no runtime network. The migrations directory ships in the PyInstaller
bundle (``packaging/aram.spec``) and is located relative to this module in a
repo checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy.engine import Engine

from aram_backend.database import build_engine
from aram_backend.db_triggers import expected_trigger_names, installed_trigger_names


class SchemaError(RuntimeError):
    """Raised when the schema cannot be migrated or the trigger set is incomplete."""


def migrations_dir() -> Path:
    """Locate the Alembic migrations (PyInstaller bundle or repo checkout)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "migrations"
        if bundled.is_dir():
            return bundled
    # backend/src/aram_backend/services/schema.py -> backend/migrations
    return Path(__file__).resolve().parents[3] / "migrations"


def alembic_config(database_url: str) -> Config:
    """A Config that targets exactly ``database_url`` without mutating the env.

    ``env.py`` prefers ``config.attributes['database_url']`` over the ambient
    settings URL, so the migration runs against the database the caller named
    (the desktop data dir, a restored backup) rather than ``ARAM_DATABASE_URL``.
    """
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir()))
    cfg.attributes["database_url"] = database_url
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def current_revision(database_url: str) -> str | None:
    """The stamped Alembic revision, or ``None`` for an unversioned database."""
    engine = build_engine(database_url)
    try:
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()


def upgrade_to_head(database_url: str) -> str:
    """Run ``alembic upgrade head`` and return the resulting revision id."""
    command.upgrade(alembic_config(database_url), "head")
    revision = current_revision(database_url)
    if revision is None:
        raise SchemaError("alembic upgrade head left no version stamp")
    return revision


def missing_triggers(engine: Engine) -> frozenset[str]:
    """Expected D-07 triggers absent from the database (empty when complete)."""
    return expected_trigger_names(engine.dialect.name) - installed_trigger_names(engine)


def require_triggers(engine: Engine) -> None:
    """Fail loudly if any D-07 trigger is missing after a migration/restore."""
    missing = missing_triggers(engine)
    if missing:
        raise SchemaError(
            "trigger check failed after migration; missing: " + ", ".join(sorted(missing))
        )


__all__ = [
    "SchemaError",
    "migrations_dir",
    "alembic_config",
    "current_revision",
    "upgrade_to_head",
    "missing_triggers",
    "require_triggers",
]
