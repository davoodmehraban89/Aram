"""Synthetic real-DB/evaluator probes, not a persisted migration acceptance."""

import json
from dataclasses import replace

import pytest
from sqlalchemy import event

from aram_backend.domain.formula_bindings import BindingError, Target
from aram_backend.models import MappingRule, NoteDefinition
from aram_backend.services.legacy_identity_probe import (
    bind_legacy_snapshot,
    evaluate_legacy_snapshot,
    read_legacy_snapshot,
)
from aram_backend.services.note_engine import evaluate_note
from test_note_engine import _row, _seed
from test_statement_build import _note


def test_actual_legacy_resolver_retargets_on_rename_while_bound_identity_does_not(session):
    year = _seed(session)
    target = _note(session, year, "8", "Synthetic source", "BS", "Assets")
    row = _row(session, target, 0, "Synthetic amount", 'acct("148348")')
    derived = _note(session, year, "10", "Synthetic derived", "BS", "Assets")
    derived_row = _row(session, derived, 0, "Synthetic total", 'note("8",0)+5')
    session.flush()
    before = read_legacy_snapshot(session, year.id)
    bound = bind_legacy_snapshot(before)
    identity = f"legacy-row:{derived_row.id}"
    assert evaluate_note(session, derived.id)["rows"][0]["value"] == "105"
    assert evaluate_legacy_snapshot(before, bound)[identity] == "105"
    target.note_number = "9"
    session.flush()
    inserted = _note(session, year, "8", "Different synthetic source", "BS", "Assets")
    _row(session, inserted, 0, "Different amount", "900")
    session.flush()
    assert (
        evaluate_note(session, derived.id)["rows"][0]["value"] == "905"
    )  # Existing defect, not accepted semantics.
    after = read_legacy_snapshot(session, year.id)
    after_bound = {**bind_legacy_snapshot(after), identity: bound[identity]}
    assert evaluate_legacy_snapshot(after, after_bound)[identity] == "105"
    assert bound[identity].calls[0].target == Target(
        f"legacy-note:{target.id}", f"legacy-row:{row.id}"
    )
    assert (
        evaluate_legacy_snapshot(before, bound)[identity] == "105"
    )  # Old in-memory snapshot reconstructs.


def test_legacy_definition_revisions_are_never_collapsed_and_unknown_configuration_is_lossless(
    session,
):
    year = _seed(session)
    first = _note(session, year, "8", "Synthetic old", "BS", "Assets")
    _row(session, first, 0, "Old", "100")
    configuration = {
        "statement": "BS",
        "section": "Assets",
        "rounding_unit": "row",
        "role": "cash",
        "display_group": {"level": "T2_CODE"},
        "unknown": {"future": [1, None, {"key": "value"}]},
    }
    second = NoteDefinition(
        year_id=year.id,
        note_number="8",
        version=2,
        title="Synthetic latest",
        configuration_json=configuration,
    )
    session.add(second)
    session.flush()
    _row(session, second, 0, "Latest", "900")
    for i, note in enumerate([first, second]):
        session.add(
            MappingRule(
                year_id=year.id,
                rule_key=f"synthetic-{i}",
                account_code=f"synthetic-{i}",
                target_note_id=note.id,
                mapping_type="closing",
            )
        )
    derived = _note(session, year, "9", "Synthetic derived", "BS", "Assets")
    row = _row(session, derived, 0, "Uses latest", 'note("8",0)')
    session.flush()
    snapshot = read_legacy_snapshot(session, year.id)
    candidates = [note for note in snapshot.notes if note.number == "8"]
    assert len(candidates) == 2 and len({note.identity for note in candidates}) == 2
    latest = next(note for note in candidates if note.legacy_id == second.id)
    assert json.loads(latest.configuration) == configuration
    bindings = bind_legacy_snapshot(snapshot)
    assert bindings[f"legacy-row:{row.id}"].calls[0].target.note == latest.identity
    assert evaluate_note(session, derived.id)["rows"][0]["value"] == "900"
    assert evaluate_legacy_snapshot(snapshot, bindings)[f"legacy-row:{row.id}"] == "900"


def test_local_row_identity_survives_safe_reorder_and_refuses_forward_dependency(session):
    year = _seed(session)
    note = _note(session, year, "8", "Synthetic rows", "BS", "Assets")
    source = _row(session, note, 0, "Source", "100")
    derived = _row(session, note, 1, "Derived", "row(0)+2")
    session.flush()
    before = read_legacy_snapshot(session, year.id)
    bindings = bind_legacy_snapshot(before)
    changed = replace(
        before,
        notes=tuple(
            replace(
                n,
                rows=tuple(
                    replace(r, order=2 if r.identity == f"legacy-row:{source.id}" else 3)
                    for r in n.rows
                ),
            )
            for n in before.notes
        ),
    )
    assert evaluate_legacy_snapshot(changed, bindings)[f"legacy-row:{derived.id}"] == "102"
    invalid = replace(
        before,
        notes=tuple(
            replace(
                n,
                rows=tuple(
                    replace(r, order=4 if r.identity == f"legacy-row:{source.id}" else 1)
                    for r in n.rows
                ),
            )
            for n in before.notes
        ),
    )
    with pytest.raises(BindingError, match="earlier"):
        evaluate_legacy_snapshot(invalid, bindings)


def test_probe_has_no_database_writes_and_does_not_infer_legacy_subnote_parentage(session):
    year = _seed(session)
    root = _note(session, year, "7-1", "Hyphenated synthetic root", "BS", "Assets")
    _row(session, root, 0, "Root row", "100")
    other = _note(session, year, "9", "Other synthetic root", "BS", "Assets")
    row = _row(session, other, 0, "Cross root", 'note("7-1",0)')
    session.flush()
    statements = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        snapshot = read_legacy_snapshot(session, year.id)
        bindings = bind_legacy_snapshot(snapshot)
        assert evaluate_legacy_snapshot(snapshot, bindings)[f"legacy-row:{row.id}"] == "100"
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements and all(
        statement.lstrip().upper().startswith("SELECT") for statement in statements
    )
    assert not session.new and not session.dirty and not session.deleted
    root.title = "Pending local edit"
    with pytest.raises(BindingError, match="clean"):
        read_legacy_snapshot(session, year.id)


def test_probe_rejects_unknown_year_and_unknown_parentage(session):
    with pytest.raises(BindingError, match="fiscal year"):
        read_legacy_snapshot(session, 999999)
    year = _seed(session)
    note = _note(session, year, "7", "Synthetic root", "BS", "Assets")
    _row(session, note, 0, "Unknown child", 'subnote("7","1",0)')
    session.flush()
    with pytest.raises(BindingError, match="hierarchy is unknown"):
        bind_legacy_snapshot(read_legacy_snapshot(session, year.id))


def test_cross_year_target_is_not_visible_to_the_probe(session):
    from aram_backend.models import FiscalYear

    year = _seed(session)
    foreign = FiscalYear(company_id=year.company_id, year=1403)
    session.add(foreign)
    session.flush()
    target = _note(session, foreign, "8", "Other year synthetic root", "BS", "Assets")
    _row(session, target, 0, "Foreign row", "900")
    source = _note(session, year, "9", "Selected year synthetic root", "BS", "Assets")
    _row(session, source, 0, "Invalid reference", 'note("8",0)')
    session.flush()
    with pytest.raises(BindingError, match="root reference not found"):
        bind_legacy_snapshot(read_legacy_snapshot(session, year.id))


def test_bound_probe_retains_note_level_cycles_missing_bindings_and_exact_rial_policy(session):
    year = _seed(session)
    note = _note(session, year, "8", "Synthetic exact values", "BS", "Assets")
    first = _row(session, note, 0, "Exact synthetic rial", "9007199254740993123")
    result = _row(session, note, 1, "Sum", "sum(abs(row(0)),5)")
    session.flush()
    snapshot = read_legacy_snapshot(session, year.id)
    bindings = bind_legacy_snapshot(snapshot)
    assert (
        evaluate_legacy_snapshot(snapshot, bindings)[f"legacy-row:{result.id}"]
        == "9007199254740993128"
    )
    with pytest.raises(BindingError, match="missing or stale"):
        evaluate_legacy_snapshot(snapshot, {})
    first.formula_logic = 'note("8",1)'
    session.flush()
    snapshot = read_legacy_snapshot(session, year.id)
    with pytest.raises(BindingError, match="circular"):
        evaluate_legacy_snapshot(snapshot, bind_legacy_snapshot(snapshot))
