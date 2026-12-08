"""Synthetic executable architecture examples, not a database migration test."""

from dataclasses import replace

import pytest

from aram_backend.domain.note_identity_plan import (
    BoundReference,
    IdentityNote,
    IdentityPlanError,
    delete_note,
    insert_after,
    validate,
)


def baseline():
    return tuple(IdentityNote(f"stable-{i}", str(i), f"Synthetic {i}", i - 1) for i in range(1, 10))


def test_insert_between_seven_eight_preserves_logical_targets_and_prior_revision():
    before = baseline()
    references = (
        BoundReference("account", "stable-8", "mapping"),
        BoundReference("stable-1", "stable-8", "formula"),
    )
    new = IdentityNote("inserted", "7a", "Inserted synthetic", 0)
    plan = insert_after(before, new, "stable-7", "renumber", references)
    after = {note.identity: note for note in plan.notes}
    assert after["inserted"].number == "8"
    assert after["stable-8"].number == "9"
    assert after["stable-8"].revision == 2
    assert before[7].number == "8" and before[7].revision == 1
    assert plan.references == references
    assert all(ref.target == "stable-8" for ref in plan.references)
    assert [(c.identity, c.before, c.after) for c in plan.changes] == [
        ("stable-8", "8", "9"),
        ("stable-9", "9", "10"),
        ("inserted", None, "8"),
    ]


def test_preserve_policy_never_renumbers_existing_notes():
    before = baseline()
    plan = insert_after(
        before, IdentityNote("inserted", "7a", "Inserted", 0), "stable-7", "preserve"
    )
    assert {n.identity: n.number for n in plan.notes if n.identity != "inserted"} == {
        n.identity: n.number for n in before
    }
    with pytest.raises(IdentityPlanError, match="duplicate sibling"):
        insert_after(before, IdentityNote("inserted", "8", "Collision", 0), "stable-7", "preserve")


@pytest.mark.parametrize("kind", ["mapping", "formula"])
def test_delete_inbound_reference_is_refused_without_any_mutation(kind):
    before = baseline()
    with pytest.raises(IdentityPlanError, match="unresolved inbound"):
        delete_note(before, "stable-8", "renumber", (BoundReference("source", "stable-8", kind),))
    assert before == baseline()


@pytest.mark.parametrize("policy,expected", [("preserve", "9"), ("renumber", "8")])
def test_explicit_delete_is_a_new_tombstone_revision(policy, expected):
    before = baseline()
    plan = delete_note(before, "stable-8", policy)
    after = {note.identity: note for note in plan.notes}
    assert after["stable-8"].deleted and after["stable-8"].revision == 2
    assert after["stable-9"].number == expected
    assert not before[7].deleted
    assert any(c.identity == "stable-8" and c.after is None for c in plan.changes)


def test_subnote_numbers_are_scoped_to_parent_and_parent_delete_has_no_cascade():
    notes = baseline() + (IdentityNote("child", "1", "Subnote", 0, parent="stable-7"),)
    validate(notes)
    with pytest.raises(IdentityPlanError, match="children explicitly"):
        delete_note(notes, "stable-7", "preserve")
    plan = insert_after(
        notes,
        IdentityNote("child2", "2", "Second subnote", 0, parent="stable-7"),
        "child",
        "renumber",
    )
    assert next(n for n in plan.notes if n.identity == "stable-8").number == "8"
    with pytest.raises(IdentityPlanError, match="root parent"):
        validate(notes + (IdentityNote("grandchild", "1", "Not supported", 0, parent="child"),))


@pytest.mark.parametrize(
    "mutation", ["identity", "anchor", "policy", "position", "number", "parent", "revision"]
)
def test_invalid_plan_fails_closed(mutation):
    notes = baseline()
    new = IdentityNote("inserted", "7a", "New", 0)
    if mutation == "identity":
        new = replace(new, identity="stable-8")
    elif mutation == "anchor":
        with pytest.raises(IdentityPlanError):
            insert_after(notes, new, "missing", "preserve")
        return
    elif mutation == "policy":
        with pytest.raises(IdentityPlanError):
            insert_after(notes, new, "stable-7", "unknown")
        return
    elif mutation == "parent":
        new = replace(new, parent="missing")
    elif mutation == "revision":
        new = replace(new, revision=2)
    else:
        changed = replace(
            notes[1], **{mutation: notes[0].position if mutation == "position" else "1"}
        )
        notes = (notes[0], changed) + notes[2:]
    with pytest.raises(IdentityPlanError):
        insert_after(notes, new, None, "preserve")


def test_delete_missing_and_insert_deleted_are_refused():
    with pytest.raises(IdentityPlanError):
        delete_note(baseline(), "missing", "preserve")
    with pytest.raises(IdentityPlanError):
        insert_after(
            baseline(), IdentityNote("new", "x", "Deleted", 0, deleted=True), None, "preserve"
        )
