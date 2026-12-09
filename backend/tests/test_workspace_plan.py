"""Synthetic stage2 contract tests; pure preview is not apply acceptance."""

from dataclasses import replace

import pytest

from aram_backend.domain.workspace_plan import (
    Change,
    Dependency,
    Graph,
    Mapping,
    Note,
    PlanError,
    preview,
)


def graph():
    notes = tuple(
        Note(str(i), None, i - 1, str(i), f"Synthetic {i}", "BS", "Assets") for i in range(1, 10)
    )
    notes = tuple(
        replace(n, rows=("amount",), configuration='{"unknown":{"retain":[null,7]}}')
        if n.id == "8"
        else replace(n, rows=("derived",))
        if n.id == "9"
        else n
        for n in notes
    )
    return Graph(1, 1, notes, (Dependency("derived", "8", "amount"),), (Mapping("m1", "8"),))


def test_insert_preserves_numbers_unless_explicit_renumber_and_reports_destinations():
    original = graph()
    inserted = Note("new", None, 7, "", "Synthetic inserted", "BS", "Assets")
    change = Change("insert", "new", position=7, inserted=inserted)
    kept = preview(original, change)
    assert next(n for n in kept.proposed.notes if n.id == "8").number == "8"
    assert kept.affected_formula_rows == ()
    renumbered = preview(original, replace(change, renumber=True))
    assert next(n for n in renumbered.proposed.notes if n.id == "8").number == "9"
    assert renumbered.proposed.dependencies == original.dependencies
    assert renumbered.proposed.mappings == original.mappings
    assert renumbered.affected_formula_rows == ("derived",)
    assert renumbered.affected_mappings == ("m1",)
    assert next(n for n in original.notes if n.id == "8").number == "8"


def test_delete_explains_formula_row_and_mapping_without_mutation():
    original = graph()
    result = preview(original, Change("delete", "8"))
    assert result.proposed == original
    assert {(b.kind, b.identity, b.target) for b in result.blockers} == {
        ("formula", "derived", "amount"),
        ("mapping", "m1", "8"),
    }


def test_parent_move_qualified_numbers_and_unknown_configuration():
    original = graph()
    child = Note("child", "7", 0, "1", "Synthetic child", "BS", "Assets")
    initial = preview(original, Change("insert", "child", parent="7", inserted=child)).proposed
    moved = preview(initial, Change("move", "child", parent="8"))
    assert moved.addresses[0].before == ("7", "1")
    assert moved.addresses[0].after == ("8", "1")
    assert any(b.kind == "child" for b in preview(initial, Change("delete", "7")).blockers)
    updated = preview(
        original, Change("update", "8", title="Renamed", configuration_patch='{"role":"cash"}')
    )
    import json

    configuration = json.loads(next(n for n in updated.proposed.notes if n.id == "8").configuration)
    assert configuration == {"unknown": {"retain": [None, 7]}, "role": "cash"}


@pytest.mark.parametrize(
    "change",
    [
        Change("move", "8", parent="absent"),
        Change("move", "8", parent="8"),
        Change("move", "8", position=99),
        Change("update", "8", number="7"),
        Change("update", "absent"),
        Change("update", "8", statement="INVALID"),
    ],
)
def test_invalid_proposals_fail_closed(change):
    with pytest.raises(PlanError):
        preview(graph(), change)
