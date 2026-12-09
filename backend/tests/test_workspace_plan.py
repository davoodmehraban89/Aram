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


def test_delete_and_cross_parent_departure_leave_contiguous_positions():
    original = Graph(
        1,
        1,
        tuple(
            Note(key, None, i, str(i + 1), key, "BS", "Assets")
            for i, key in enumerate(("a", "b", "c"))
        ),
    )
    deleted = preview(original, Change("delete", "a")).proposed
    assert [(n.id, n.position) for n in deleted.notes] == [("b", 0), ("c", 1)]
    unchanged = preview(deleted, Change("move", "b", position=0)).proposed
    assert unchanged == deleted
    children = tuple(
        Note(key, "a", i, str(i + 1), key, "BS", "Assets") for i, key in enumerate(("x", "y", "z"))
    )
    with_children = replace(original, notes=original.notes + children)
    moved = preview(with_children, Change("move", "x", parent="b", position=0)).proposed
    assert [(n.id, n.position) for n in moved.notes if n.parent == "a"] == [("y", 0), ("z", 1)]
    again = preview(moved, Change("move", "y", parent="a", position=0)).proposed
    assert again == moved


def test_unknown_json_numbers_remain_exact_for_empty_and_nonempty_patches():
    import json
    from decimal import Decimal

    encoded = '{"future":9007199254740993.0,"nested":[1.00000000000000000001,1e400],"bool":true,"null":null}'
    original = Graph(1, 1, (Note("a", None, 0, "1", "A", "BS", "Assets", encoded),))
    renamed = preview(original, Change("update", "a", title="Renamed")).proposed.notes[0]
    assert renamed.configuration == encoded
    patched = preview(
        original, Change("update", "a", configuration_patch='{"new":9007199254740995.0}')
    ).proposed.notes[0]
    data = json.loads(patched.configuration, parse_float=Decimal)
    assert data["future"] == Decimal("9007199254740993.0")
    assert data["nested"] == [Decimal("1.00000000000000000001"), Decimal("1e400")]
    assert data["new"] == Decimal("9007199254740995.0")
    assert data["bool"] is True and data["null"] is None


@pytest.mark.parametrize("encoded", ['{"x":NaN}', '{"x":Infinity}', "[]"])
def test_non_object_or_nonfinite_configuration_fails_closed(encoded):
    with pytest.raises(PlanError):
        preview(graph(), Change("update", "8", configuration_patch=encoded))


def test_explicit_child_renumber_only_changes_selected_parent_siblings():
    roots = (
        Note("r7", None, 0, "7", "Seven", "BS", "Assets"),
        Note("r8", None, 1, "8", "Eight", "BS", "Assets"),
    )
    children = (
        Note("a", "r7", 0, "5", "A", "BS", "Assets"),
        Note("b", "r7", 1, "6", "B", "BS", "Assets"),
        Note("c", "r8", 0, "9", "C", "BS", "Assets"),
    )
    original = Graph(1, 1, roots + children)
    result = preview(original, Change("update", "a", renumber=True)).proposed
    numbers = {n.id: n.number for n in result.notes}
    assert numbers == {"r7": "7", "r8": "8", "a": "1", "b": "2", "c": "9"}
    root_result = preview(original, Change("update", "r7", renumber=True)).proposed
    assert {n.id: n.number for n in root_result.notes} == {
        "r7": "1",
        "r8": "2",
        "a": "5",
        "b": "6",
        "c": "9",
    }
