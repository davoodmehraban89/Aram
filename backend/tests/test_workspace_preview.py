"""Synthetic real-DB retained-preview bridge; no apply or live freshness claim."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.workspace_plan import Change, Note
from aram_backend.models import MappingRule, NoteDefinition, NoteRow, WorkspaceHead
from aram_backend.services.workspace_identity import capture, reconstruct
from aram_backend.services.workspace_preview import WorkspacePreviewError, preview_revision
from test_note_engine import _row
from test_workspace_identity import _formula_year
from test_workspace_identity import identity_engine as identity_engine


def _captured(engine):
    year, eight, target, derived, row = _formula_year(engine)
    with Session(engine) as session:
        mapping = MappingRule(
            year_id=year,
            rule_key="synthetic-bridge",
            account_code="synthetic-bridge",
            target_note_id=eight,
            mapping_type="closing",
        )
        session.add(mapping)
        session.flush()
        mapping_id = mapping.id
        session.commit()
    return year, eight, target, derived, row, mapping_id, capture(engine, year)


def test_bridge_keeps_uuid_destinations_and_only_previews_retained_inputs(identity_engine):
    engine = identity_engine
    year, eight, target, _, row, mapping_id, receipt = _captured(engine)
    ids = receipt["document"]["identities"]
    with Session(engine) as session:
        result = preview_revision(
            session,
            year,
            1,
            receipt["digest"],
            Change("update", ids[f"legacy-note:{eight}"], number="9"),
        )
        assert result.affected_formula_rows == (ids[f"legacy-row:{row}"],)
        assert result.affected_mappings == (ids[f"legacy-mapping:{mapping_id}"],)
        assert result.proposed.dependencies[0].target_row == ids[f"legacy-row:{target}"]
        assert session.get(NoteDefinition, eight).note_number == "8"
        assert session.get(WorkspaceHead, year).revision == 1
        assert reconstruct(session, year, 1) == receipt
        blocked = preview_revision(
            session, year, 1, receipt["digest"], Change("delete", ids[f"legacy-note:{eight}"])
        )
        assert {b.kind for b in blocked.blockers} == {"mapping", "formula"}


def test_wrong_year_digest_stale_head_and_dirty_session_refused(identity_engine):
    engine = identity_engine
    year, eight, _, _, _, _, receipt = _captured(engine)
    change = Change(
        "update", receipt["document"]["identities"][f"legacy-note:{eight}"], title="Preview"
    )
    with Session(engine) as session:
        for bad_year, bad_revision, bad_digest in (
            (year + 100, 1, receipt["digest"]),
            (year, 2, receipt["digest"]),
            (year, 1, "0" * 64),
        ):
            with pytest.raises(WorkspacePreviewError):
                preview_revision(session, bad_year, bad_revision, bad_digest, change)
        session.get(NoteDefinition, eight).title = "Uncommitted"
        with pytest.raises(WorkspacePreviewError, match="clean read-only"):
            preview_revision(session, year, 1, receipt["digest"], change)
        session.rollback()
        session.get(NoteDefinition, eight).title = "Committed source edit"
        session.commit()
        # Explicitly a retained-revision preview, not live-source freshness.
        retained = preview_revision(session, year, 1, receipt["digest"], change)
        assert retained.proposed.revision == 1
    capture(engine, year)
    with Session(engine) as session:
        with pytest.raises(WorkspacePreviewError, match="stale"):
            preview_revision(session, year, 1, receipt["digest"], change)


def test_legacy_versions_are_diagnosed_not_grouped(identity_engine):
    engine = identity_engine
    year, eight, *_ = _formula_year(engine)
    with Session(engine) as session:
        second = NoteDefinition(
            year_id=year,
            note_number="8",
            version=2,
            title="Synthetic revision",
            configuration_json={"statement": "BS", "section": "Assets"},
        )
        session.add(second)
        session.flush()
        _row(session, second, 0, "Latest", "200")
        second_id = second.id
        session.commit()
    receipt = capture(engine, year)
    with Session(engine) as session:
        with pytest.raises(WorkspacePreviewError) as caught:
            preview_revision(session, year, 1, receipt["digest"], Change("update", "unused"))
        diagnostic = next(
            d for d in caught.value.diagnostics if d["code"] == "LEGACY_ADDRESS_AMBIGUOUS"
        )
        assert diagnostic["column"] == "note_number"
        assert {c["legacy_note_id"] for c in diagnostic["candidates"]} == {eight, second_id}
        assert (
            len(session.scalars(select(NoteDefinition).where(NoteDefinition.year_id == year)).all())
            == 4
        )


def test_unresolved_binding_and_metadata_have_exact_locations(identity_engine):
    engine = identity_engine
    year, eight, _, _, row = _formula_year(engine)
    with Session(engine) as session:
        session.get(NoteRow, row).formula_logic = 'note("missing",0)'
        session.get(NoteDefinition, eight).configuration_json = {"unknown": {"retained": True}}
        session.commit()
    receipt = capture(engine, year)
    with Session(engine) as session:
        with pytest.raises(WorkspacePreviewError) as caught:
            preview_revision(session, year, 1, receipt["digest"], Change("delete", "unused"))
        locations = {(d.get("legacy_note_id"), d["column"]) for d in caught.value.diagnostics}
        assert (eight, "configuration.statement") in locations
        assert (eight, "configuration.section") in locations
        assert any(d.get("row_id") == f"legacy-row:{row}" for d in caught.value.diagnostics)


def test_insert_preview_ids_are_ephemeral_server_owned_not_client_claims(identity_engine):
    engine = identity_engine
    year, *_rest, receipt = _captured(engine)
    change = Change(
        "insert",
        "client-claimed-id",
        position=0,
        inserted=Note("client-claimed-id", None, 0, "", "Synthetic inserted", "BS", "Assets"),
    )
    with Session(engine) as session:
        first = preview_revision(session, year, 1, receipt["digest"], change)
        second = preview_revision(session, year, 1, receipt["digest"], change)
        old_ids = {n.id for n in first.proposed.notes if n.number}
        first_new = {n.id for n in first.proposed.notes} - old_ids
        second_new = {n.id for n in second.proposed.notes} - old_ids
        assert len(first_new) == len(second_new) == 1
        assert first_new != second_new
        assert "client-claimed-id" not in first_new | second_new
        assert session.get(WorkspaceHead, year).revision == 1
