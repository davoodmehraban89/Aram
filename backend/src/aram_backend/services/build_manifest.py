"""Deterministic evaluated-input attestation, not an inferred source archive.

Ledger rows are streamed into a hash; exact contributor details remain in line
snapshots. Pack origin and indirect manual-input links cannot be reconstructed
from today's build arguments and are explicitly not claimed here.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from aram_backend.domain.adjustment import Adjustment
from aram_backend.models import (
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    SourceDocument,
)


def _json(value: Any) -> bytes:
    def exact(item: Any) -> str:
        if isinstance(item, Decimal):
            return str(item)
        raise TypeError(f"unsupported manifest type: {type(item).__name__}")

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
        default=exact,
    ).encode("utf-8")


def _record(obj: Any) -> dict[str, Any]:
    return {
        column.key: getattr(obj, column.key)
        for column in inspect(type(obj)).columns
        if column.key not in {"created_at", "updated_at"}
    }


def ledger_digest(rows: Iterable[LedgerBalance]) -> str:
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda item: item.id):
        digest.update(_json(_record(row)))
        digest.update(b"\n")
    return digest.hexdigest()


def verify_manifest(manifest: dict[str, Any]) -> bool:
    """Verify retained input contents against their digest (not a signature)."""
    return manifest.get("sha256") == hashlib.sha256(_json(manifest["inputs"])).hexdigest()


def _module_evidence(path: Path) -> dict[str, str | None]:
    # Frozen distributions may omit .py files: unavailable is not a fake hash.
    try:
        return {"status": "available", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    except FileNotFoundError:
        return {"status": "unavailable", "sha256": None}


def capture_build_manifest(
    session: Session,
    year: FiscalYear,
    balances: list[LedgerBalance],
    notes: list[NoteDefinition],
    rules: list[MappingRule],
    adjustments: tuple[Adjustment, ...],
    statement_types: tuple[str, ...],
    sign_policy: dict[str, dict[str, int]],
) -> dict[str, Any]:
    root = Path(__file__).resolve().parent.parent
    modules = (
        "services/build_manifest.py",
        "services/statement_build.py",
        "services/statement_presentation.py",
        "domain/money.py",
        "domain/display_group.py",
    )
    sources = []
    for source_id in sorted({row.source_document_id for row in balances}):
        source = session.get(SourceDocument, source_id)
        sources.append(
            {
                "id": source_id,
                "filename": source.filename if source else None,
                "file_hash": source.file_hash if source else None,
            }
        )
    inputs = {
        "schema": 1,
        "scope": "evaluated_build_candidates",
        "company_id": year.company_id,
        "year_id": year.id,
        "year": year.year,
        "statement_types": sorted(statement_types),
        "ledger": {
            "count": len(balances),
            "sha256": ledger_digest(balances),
            "import_versions": sorted({row.import_version for row in balances}),
            "encoding": "id-sorted canonical exact JSON records plus LF; timestamps excluded",
        },
        "sources": sources,
        "notes": [_record(note) for note in sorted(notes, key=lambda item: item.id)],
        "mappings": [_record(rule) for rule in sorted(rules, key=lambda item: item.id)],
        "adjustments": [asdict(adj) for adj in adjustments],
        "sign_policy": sign_policy,
        "rounding_contract": "per-note row/total, half-up million rial",
        "engine_modules_sha256": {name: _module_evidence(root / name) for name in modules},
        "pack_origin": {
            "status": "unknown",
            "reason": "no verified pack-install identity in build arguments; effective note configuration retained",
        },
        "manual_inputs": {
            "consumed": [],
            "status": "not_directly_consumed_by_statement_build",
            "adjustment_input_links": "unknown unless supplied in adjustment evidence",
        },
    }
    # JSON roundtrip detaches ORM JSON and normalizes exact Decimal strings.
    frozen = json.loads(_json(inputs))
    return {"inputs": frozen, "sha256": hashlib.sha256(_json(frozen)).hexdigest()}
