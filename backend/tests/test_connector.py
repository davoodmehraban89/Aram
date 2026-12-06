"""Declarative template connector (P7): external vocabulary → validated pack."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.connector import (
    CONNECTOR_SCHEMA,
    ConnectorError,
    load_connector,
    parse_connector,
    to_pack,
)
from aram_backend.domain.pack import load_pack

_REPO = Path(__file__).resolve().parents[2]
_CONNECTOR = _REPO / "packs" / "demo-co-2" / "connector.json"
_PACK = _REPO / "packs" / "demo-co-2" / "pack.json"


def _doc() -> dict:
    return json.loads(_CONNECTOR.read_text(encoding="utf-8"))


def _note(**overrides) -> dict:
    base = {
        "external_id": "X-1",
        "printed": "1",
        "title": "درآمد",
        "kind": "K1",
        "source": "L",
        "statement": "IS",
        "lines": ["فروش"],
    }
    base.update(overrides)
    return base


def _minimal(**overrides) -> dict:
    doc = {
        "schema": CONNECTOR_SCHEMA,
        "connector_id": "c1",
        "version": "1.0.0",
        "company_label": "شرکت آزمون",
        "notes": [_note()],
        "internal_to_printed": {"X-1": "1"},
        "statements": [
            {
                "statement": "IS",
                "title": "سود و زیان",
                "rows": [
                    {"order": 0, "label": "درآمد", "note": {"internal": "X-1", "printed": "1"}}
                ],
            }
        ],
    }
    doc.update(overrides)
    return doc


def test_shipped_connector_emits_a_valid_pack_matching_the_committed_pack():
    """The connector and the committed pack describe the same company."""
    connector = load_connector(_CONNECTOR)
    built = to_pack(connector, pack_id="demo-co-2", version="1.0.0")
    committed = load_pack(_PACK)
    assert built.pack_id == committed.pack_id
    assert built.company_label == committed.company_label
    assert {s.statement for s in built.statements} == {s.statement for s in committed.statements}
    assert len(built.notes) == len(committed.notes)
    # the connector's own external ids are what it maps; the pack keeps them as
    # internal_ids so the engine can resolve printed numbers in either direction
    # the committed pack IS the connector's output: one source of truth, so a
    # hand-edited pack can never drift from the mapping that produced it
    assert built.internal_to_printed == connector.internal_to_printed
    assert committed.internal_to_printed == built.internal_to_printed
    assert committed.company_label == built.company_label
    assert [n.printed for n in committed.notes] == [n.printed for n in built.notes]


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (lambda d: d.update(schema="aram.connector/v2"), "schema must be"),
        (lambda d: d.update(connector_id=""), "connector_id required"),
        (lambda d: d.update(version=""), "version required"),
        (lambda d: d.update(company_label=""), "company_label required"),
        (lambda d: d.update(notes=[]), "notes must be a non-empty list"),
        (lambda d: d.update(internal_to_printed={}), "internal_to_printed required"),
        (lambda d: d.update(statements=[]), "statements must be a non-empty list"),
    ],
)
def test_invalid_documents_are_refused(mutate, match):
    doc = _minimal()
    mutate(doc)
    with pytest.raises(ConnectorError, match=match):
        parse_connector(doc)


def test_unknown_kind_and_source_are_refused():
    with pytest.raises(ConnectorError, match="kind"):
        parse_connector(_minimal(notes=[_note(kind="K99")]))
    with pytest.raises(ConnectorError, match="source"):
        parse_connector(_minimal(notes=[_note(source="Z")]))


def test_duplicate_external_and_printed_notes_are_refused():
    with pytest.raises(ConnectorError, match="duplicate external note"):
        parse_connector(_minimal(notes=[_note(), _note(printed="2")]))
    with pytest.raises(ConnectorError, match="printed note .* declared twice"):
        parse_connector(_minimal(notes=[_note(), _note(external_id="X-2")]))


def test_unmapped_internal_note_is_refused_never_assumed_identity():
    """The K-4 trap: an internal note with no declared map entry must block."""
    doc = _minimal()
    doc["statements"][0]["rows"][0]["note"] = {"internal": "X-9", "printed": "1"}
    with pytest.raises(ConnectorError, match="never assume identity"):
        parse_connector(doc)


def test_row_printing_a_note_no_note_declares_is_refused():
    doc = _minimal()
    doc["statements"][0]["rows"][0]["note"] = {"internal": "X-1", "printed": "7"}
    doc["internal_to_printed"] = {"X-1": "7"}
    with pytest.raises(ConnectorError, match="no note declares"):
        parse_connector(doc)


def test_row_map_disagreement_is_refused():
    doc = _minimal()
    doc["internal_to_printed"] = {"X-1": "2"}
    with pytest.raises(ConnectorError, match="internal_to_printed maps"):
        parse_connector(doc)


def test_statement_row_without_note_is_allowed_for_totals():
    doc = _minimal()
    doc["statements"][0]["rows"].append(
        {"order": 1, "label": "جمع", "is_total": True, "sums": ["X-1"]}
    )
    connector = parse_connector(doc)
    assert len(connector.statements[0]["rows"]) == 2


def test_to_pack_requires_ids_and_revalidates_through_the_engine():
    connector = parse_connector(_minimal())
    with pytest.raises(ConnectorError, match="pack_id required"):
        to_pack(connector, pack_id="  ", version="1.0.0")
    with pytest.raises(ConnectorError, match="pack version required"):
        to_pack(connector, pack_id="p", version="")
    pack = to_pack(connector, pack_id="p", version="1.0.0")
    assert pack.company_label == "شرکت آزمون"


# --------------------------------------------------------------- P9 shadow run
def test_two_companies_build_side_by_side_from_data_only():
    """P9 two-company shadow run: independent packs, one engine, no code change."""
    first = load_pack(_REPO / "packs" / "demo-co" / "pack.json")
    second = load_pack(_PACK)
    assert first.pack_id != second.pack_id
    assert first.company_label != second.company_label
    # Different printed-note numbering for the same internal ids is exactly what a
    # second company brings; both packs must still be internally consistent.
    assert first.internal_to_printed != second.internal_to_printed
    for pack in (first, second):
        for note in pack.notes:
            assert note.printed in {str(n.printed) for n in pack.notes}
        printed = [str(n.printed) for n in pack.notes]
        assert len(printed) == len(set(printed))
    # The second company is fully described by its own data files.
    assert _CONNECTOR.is_file() and _PACK.is_file()


def test_connector_refuses_to_emit_an_invalid_pack():
    """If the emitted pack would be rejected by the engine, the connector raises."""
    doc = _minimal()
    doc["notes"] = [_note(printed="1")]
    doc["internal_to_printed"] = {"X-1": "1"}
    doc["statements"][0]["rows"] = [
        {"order": 0, "label": "a", "note": {"internal": "X-1", "printed": "1"}},
        {"order": 0, "label": "dup order", "note": {"internal": "X-1", "printed": "1"}},
    ]
    connector = parse_connector(doc)
    with pytest.raises(ConnectorError, match="emitted pack is invalid"):
        to_pack(connector, pack_id="p", version="1.0.0")


def test_empty_note_lines_and_null_statement_are_accepted():
    doc = _minimal()
    doc["notes"] = [_note(statement=None, lines=[])]
    connector = parse_connector(doc)
    assert connector.notes[0].statement is None
    pack = to_pack(connector, pack_id="p", version="1.0.0")
    # a note with no statement is legal (it belongs to no statement); the pack keeps
    # it and simply omits the optional statement field
    assert len(pack.notes) == 1
    assert pack.notes[0].printed == "1"
