"""Local backup and integrity verification (Phase 7, booklet §7/§12).

Creates a consistent snapshot of the SQLite database (sqlite3 online backup API,
safe while the app is running), copies the content-addressed source store, and
writes a manifest recording the SHA-256 of the database and every source file plus
the audit-chain verification result. ``verify_backup`` recomputes every hash and
re-checks the audit chain so a backup is provably intact before restore. Offline
desktop only: no runtime network; PostgreSQL deployments use native pg_dump.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from aram_backend.services.audit import verify_chain


class BackupError(ValueError):
    """Raised when a backup cannot be created or verified safely."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _database_path(session: Session) -> Path:
    url = cast(Engine, session.get_bind()).url
    if url.get_backend_name() != "sqlite":
        raise BackupError("local backup supports SQLite only; use pg_dump for PostgreSQL")
    database = url.database
    if not database or database == ":memory:":
        raise BackupError("cannot back up an in-memory database")
    return Path(database)


def allowed_backup_root(store_root: str | Path, backup_root: str | Path | None = None) -> Path:
    """The only folder tree a backup may be written to (R1, booklet 2.1).

    Defaults to the parent of the content-addressed source store, i.e. the local
    data directory. ``ARAM_BACKUP_ROOT`` narrows it further.
    """
    if backup_root:
        return Path(backup_root).expanduser().resolve()
    return Path(store_root).expanduser().resolve().parent


def confine_dest(
    dest: str | Path, *, store_root: str | Path, backup_root: str | Path | None = None
) -> Path:
    """Resolve ``dest`` and refuse anything outside the allowed data folder.

    Relative paths are taken inside the allowed root; ``..`` traversal, absolute
    paths elsewhere, and symlinks pointing out of the tree are all rejected
    *after* resolution, so no spelling can escape.
    """
    root = allowed_backup_root(store_root, backup_root)
    candidate = Path(dest).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise BackupError("مسیر پشتیبان باید داخل پوشهٔ دادهٔ مجاز باشد.")
    return resolved


def create_backup(
    session: Session,
    dest: str | Path,
    *,
    store_root: str | Path,
    backup_root: str | Path | None = None,
) -> dict[str, Any]:
    """Write a consistent backup directory and return its manifest."""
    dest = confine_dest(dest, store_root=store_root, backup_root=backup_root)
    if dest.exists() and any(dest.iterdir()):
        raise BackupError(f"backup destination '{dest}' is not empty")
    dest.mkdir(parents=True, exist_ok=True)

    db_path = _database_path(session)
    backup_db = dest / "aram.db"
    # Online backup API: a consistent snapshot even with concurrent writers.
    source_conn = sqlite3.connect(str(db_path))
    try:
        target_conn = sqlite3.connect(str(backup_db))
        try:
            source_conn.backup(target_conn)
        finally:
            target_conn.close()
    finally:
        source_conn.close()

    store_src = Path(store_root)
    store_dest = dest / "source_store"
    source_hashes: dict[str, str] = {}
    if store_src.exists():
        shutil.copytree(store_src, store_dest)
        for file in sorted(store_dest.rglob("*")):
            if file.is_file():
                rel = file.relative_to(store_dest).as_posix()
                source_hashes[rel] = _sha256_file(file)
    else:
        store_dest.mkdir()

    chain_ok = verify_chain(session)
    manifest: dict[str, Any] = {
        "format": "aram-backup-1",
        "created_at": datetime.now(UTC).isoformat(),
        "database_sha256": _sha256_file(backup_db),
        "source_store_sha256": source_hashes,
        "audit_chain_valid": chain_ok,
    }
    (dest / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not chain_ok:
        raise BackupError("audit chain is not intact; backup refused")
    return manifest


def verify_backup(
    backup_dir: str | Path,
    *,
    store_root: str | Path | None = None,
    backup_root: str | Path | None = None,
) -> dict[str, Any]:
    """Recompute every recorded hash and re-check the audit chain in the snapshot."""
    if store_root is not None or backup_root:
        backup_dir = confine_dest(backup_dir, store_root=store_root or "", backup_root=backup_root)
    else:
        backup_dir = Path(backup_dir)
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.exists():
        raise BackupError("manifest.json is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    db_path = backup_dir / "aram.db"
    if not db_path.exists():
        raise BackupError("aram.db is missing from the backup")
    if _sha256_file(db_path) != manifest.get("database_sha256"):
        raise BackupError("database hash mismatch; backup is corrupt")

    store_dest = backup_dir / "source_store"
    recorded: dict[str, str] = manifest.get("source_store_sha256", {})
    for rel, expected in recorded.items():
        file = store_dest / rel
        if not file.exists() or _sha256_file(file) != expected:
            raise BackupError(f"source file '{rel}' is missing or corrupt")

    # Re-verify the audit chain directly inside the backed-up database.
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT previous_hash, payload_hash, chain_hash FROM audit_entries ORDER BY id ASC"
        ).fetchall()
    finally:
        conn.close()
    previous = "0" * 64
    for prev_hash, payload_hash, chain_hash in rows:
        if prev_hash != previous:
            raise BackupError("audit chain break detected in backup")
        expected = hashlib.sha256(f"{previous}{payload_hash}".encode("ascii")).hexdigest()
        if chain_hash != expected:
            raise BackupError("audit chain hash mismatch in backup")
        previous = chain_hash

    return {
        "valid": True,
        "database_sha256": manifest["database_sha256"],
        "source_files": len(recorded),
        "audit_entries": len(rows),
    }


def restore_backup(
    backup_dir: str | Path,
    *,
    data_dir: str | Path,
    store_root: str | Path | None = None,
    backup_root: str | Path | None = None,
) -> dict[str, Any]:
    """Restore a verified backup, then migrate it to head and check triggers (R4).

    Flow (booklet 2.1 R4): ``verify_backup`` (hashes + audit chain) → copy the
    snapshot into ``data_dir`` → ``alembic upgrade head`` → re-install and verify
    the D-07 trigger set. A restored install is never served on a stale schema.

    Fail-safe: refuses to clobber an existing database or a non-empty store, and
    confines the backup read to the allowed data folder when ``store_root`` is
    given. The caller stops the app before restoring over a live data directory.
    """
    # Import here to avoid a cycle: schema -> database -> config, and backup is
    # imported by admin_api at module load.
    from aram_backend.database import build_engine, ensure_triggers
    from aram_backend.services.schema import require_triggers, upgrade_to_head

    if store_root is not None or backup_root:
        backup_dir = confine_dest(backup_dir, store_root=store_root or "", backup_root=backup_root)
    else:
        backup_dir = Path(backup_dir)
    report = verify_backup(backup_dir)

    data_dir = Path(data_dir)
    db_dest = data_dir / "aram.db"
    store_dest = data_dir / "source_store"
    if db_dest.exists():
        raise BackupError(f"restore target '{db_dest}' already exists; refusing to overwrite")
    if store_dest.exists() and any(store_dest.iterdir()):
        raise BackupError(f"restore store '{store_dest}' is not empty")
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(backup_dir / "aram.db", db_dest)
    store_src = backup_dir / "source_store"
    if store_src.exists():
        shutil.copytree(store_src, store_dest, dirs_exist_ok=True)
    else:
        store_dest.mkdir(parents=True, exist_ok=True)

    db_url = f"sqlite:///{db_dest}"
    revision = upgrade_to_head(db_url)
    engine = build_engine(db_url)
    try:
        ensure_triggers(engine)
        require_triggers(engine)
    finally:
        engine.dispose()
    return {
        **report,
        "restored_to": str(db_dest),
        "schema_revision": revision,
        "triggers_ok": True,
    }


__all__ = [
    "BackupError",
    "allowed_backup_root",
    "confine_dest",
    "create_backup",
    "verify_backup",
    "restore_backup",
]
