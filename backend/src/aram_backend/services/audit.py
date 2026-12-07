"""Hash-chained audit log (D-07, booklet §12).

Each entry's chain_hash = SHA256(previous_hash || payload_hash). The first entry
chains from a fixed genesis hash. ``verify_chain`` recomputes the whole chain and
detects any tampering with past entries (which the append-only triggers also
block at the database level).
"""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.models import AuditEntry

GENESIS_HASH = "0" * 64


def _payload_hash(action: str, actor: str, year_id: int | None, payload: dict[str, object]) -> str:
    canonical = json.dumps(
        {"action": action, "actor": actor, "year_id": year_id, "payload": payload},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _chain_hash(previous_hash: str, payload_hash: str) -> str:
    return hashlib.sha256(f"{previous_hash}{payload_hash}".encode("ascii")).hexdigest()


def append_entry(
    session: Session,
    *,
    action: str,
    actor: str = "",
    year_id: int | None = None,
    payload: dict[str, object] | None = None,
    retain_payload: bool = False,
) -> AuditEntry:
    """Append a new audit entry, chaining from the current head."""
    payload = payload or {}
    head = session.scalar(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(1))
    previous_hash = head.chain_hash if head is not None else GENESIS_HASH
    payload_hash = _payload_hash(action, actor, year_id, payload)
    entry = AuditEntry(
        year_id=year_id,
        actor=actor,
        action=action,
        payload_hash=payload_hash,
        payload_json=payload if retain_payload else None,
        previous_hash=previous_hash,
        chain_hash=_chain_hash(previous_hash, payload_hash),
    )
    session.add(entry)
    session.flush()
    return entry


def verify_chain(session: Session) -> bool:
    """Return True iff the entire audit chain is intact."""
    previous_hash = GENESIS_HASH
    entries = session.scalars(select(AuditEntry).order_by(AuditEntry.id.asc())).all()
    for entry in entries:
        if entry.payload_json is not None and entry.payload_hash != _payload_hash(
            entry.action, entry.actor, entry.year_id, entry.payload_json
        ):
            return False
        if entry.previous_hash != previous_hash:
            return False
        if entry.chain_hash != _chain_hash(previous_hash, entry.payload_hash):
            return False
        previous_hash = entry.chain_hash
    return True


__all__ = ["append_entry", "verify_chain", "GENESIS_HASH"]
