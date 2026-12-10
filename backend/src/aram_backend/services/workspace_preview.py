"""Read-only retained-revision editor preview; never a live apply authorization."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from aram_backend.domain.formula_bindings import load_binding
from aram_backend.domain.workspace_plan import (
    Change,
    Dependency,
    Graph,
    Mapping,
    Note,
    Preview,
    load_graph,
    preview,
)
from aram_backend.models import WorkspaceHead
from aram_backend.services.workspace_identity import reconstruct


class WorkspacePreviewError(ValueError):
    def __init__(self, message: str, diagnostics: tuple[dict[str, Any], ...] = ()) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


def preview_revision(
    session: Session, year_id: int, revision: int, digest: str, change: Change
) -> Preview:
    """Preview exact retained head; dirty/stale/wrong-year requests fail closed.

    No commit, capture or source mutation. Head/digest do NOT certify live legacy
    sources are unchanged. Apply needs a fresh under-lock source/version check.
    """
    return preview(retained_graph(session, year_id, revision, digest), _server_insert(change))


def retained_graph(
    session: Session, year_id: int, revision: int, digest: str, *, current: bool = True
) -> Graph:
    """Read an immutable graph; only historical read endpoints set current=False."""
    if session.new or session.dirty or session.deleted:
        raise WorkspacePreviewError("preview requires a clean read-only session")
    head = session.get(WorkspaceHead, year_id, populate_existing=True)
    if head is None or (current and head.revision != revision) or head.mode != "draft":
        raise WorkspacePreviewError("stale or missing workspace head in this year")
    receipt = reconstruct(session, year_id, revision)
    if receipt["digest"] != digest:
        raise WorkspacePreviewError("workspace digest differs; reload preview")
    document = receipt["document"]
    if "workbook" in document:
        raise WorkspacePreviewError("use the versioned workbook editor for this revision")
    if "editor_graph" in document:
        graph = load_graph(document["editor_graph"])
        return graph
    diagnostics = list(document["diagnostics"])
    identities = document["identities"]
    notes = []
    numbers: dict[str, list[dict[str, Any]]] = {}
    for position, source in enumerate(document["source"]["notes"]):
        uuid = identities[source["identity"]]
        configuration = json.loads(source["configuration"], parse_float=Decimal)
        if not isinstance(configuration, dict):
            diagnostics.append(
                {
                    "code": "CONFIGURATION_OBJECT_REQUIRED",
                    "note_id": uuid,
                    "legacy_note_id": source["legacy_id"],
                    "column": "configuration",
                    "message_fa": "تنظیمات یادداشت باید یک شیء معتبر باشد.",
                }
            )
            configuration = {}
        statement, section = configuration.get("statement"), configuration.get("section")
        for column, value in (("statement", statement), ("section", section)):
            if (
                column == "statement"
                and (not isinstance(value, str) or value not in {"BS", "IS", "CF", "EQ"})
            ) or (column == "section" and (not isinstance(value, str) or not value.strip())):
                diagnostics.append(
                    {
                        "code": "NOTE_METADATA_REQUIRED",
                        "note_id": uuid,
                        "legacy_note_id": source["legacy_id"],
                        "column": "configuration." + column,
                        "message_fa": "صورت مالی و بخش یادداشت باید صریح تعیین شوند.",
                    }
                )
        numbers.setdefault(source["number"], []).append(
            {"note_id": uuid, "legacy_note_id": source["legacy_id"], "version": source["version"]}
        )
        if not isinstance(statement, str) or not isinstance(section, str):
            continue  # Diagnostics above block the entire preview; no node is inferred.
        notes.append(
            Note(
                uuid,
                None,
                position,
                source["number"],
                source["title"],
                statement,
                section,
                source["configuration"],
                tuple(identities[row["identity"]] for row in source["rows"]),
            )
        )
    for number, candidates in numbers.items():
        if len(candidates) > 1:
            diagnostics.append(
                {
                    "code": "LEGACY_ADDRESS_AMBIGUOUS",
                    "column": "note_number",
                    "number": number,
                    "candidates": candidates,
                    "message_fa": "چند شناسه یا نسخه با این شماره وجود دارد؛ ادغام خودکار انجام نمی‌شود.",
                }
            )
    note_ids = {identities[note["identity"]] for note in document["source"]["notes"]}
    mappings = []
    for source_mapping in document["source"]["mappings"]:
        target = identities.get(f"legacy-note:{source_mapping['target_note_id']}")
        mapping_id = identities[f"legacy-mapping:{source_mapping['id']}"]
        if target not in note_ids:
            diagnostics.append(
                {
                    "code": "MAPPING_TARGET_MISSING",
                    "mapping_id": mapping_id,
                    "column": "target_note_id",
                    "legacy_target_id": source_mapping["target_note_id"],
                    "message_fa": "مقصد نگاشت در این نسخه وجود ندارد.",
                }
            )
        else:
            mappings.append(Mapping(mapping_id, target))
    if diagnostics:
        raise WorkspacePreviewError(
            "retained revision requires explicit reconciliation", tuple(diagnostics)
        )
    dependencies = tuple(
        Dependency(row_uuid, call.target.note, call.target.row)
        for row_uuid, stored in document["bindings"].items()
        for call in load_binding(stored).calls
    )
    graph = Graph(year_id, revision, tuple(notes), dependencies, tuple(mappings))
    return graph


def _server_insert(change: Change) -> Change:
    if change.operation == "insert" and change.inserted is not None:
        if change.inserted.rows:
            raise WorkspacePreviewError("insertion row identities require the versioned row editor")
        # Ephemeral preview identity only. Apply reserves it transactionally.
        uuid = str(uuid4())
        return replace(change, note=uuid, inserted=replace(change.inserted, id=uuid))
    return change
