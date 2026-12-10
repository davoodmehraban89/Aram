"""Synthetic semantic proposals only; no DB apply acceptance."""

from dataclasses import replace

import pytest

from aram_backend.domain.formula_bindings import Target, bind_formula
from aram_backend.domain.workspace_plan import Note
from aram_backend.services.workspace_batch import (
    AccountMapping,
    FormulaRow,
    Snapshot,
    propose_workbook,
)
from aram_backend.services.workspace_workbook import write_workbook


def bound(expression, target=None):
    return bind_formula(expression, lambda address: target, lambda target: None)


@pytest.fixture
def snapshot():
    return Snapshot(
        7,
        9,
        1404,
        3,
        "a" * 64,
        "b" * 64,
        notes=(
            Note(
                "n1", None, 0, "1", "Root", "BS", "assets", '{"unknown":9007199254740999}', ("r1",)
            ),
        ),
        rows=(FormulaRow("r1", "n1", 0, "Base", "1", bound("1")),),
        mappings=(AccountMapping("m1", "n1", "0010002", "closing"),),
        accounts=frozenset({"0010002"}),
    )


def content(snapshot, sheets=None, **overrides):
    period = (
        dict(
            contract_version="1.0",
            export_kind="current",
            company_id=str(snapshot.company_id),
            year_id=str(snapshot.year_id),
            fiscal_year=str(snapshot.fiscal_year),
            base_revision=str(snapshot.revision),
            base_digest=snapshot.digest,
            source_fingerprint=snapshot.source_fingerprint,
            ledger_mode="keep",
            file_id="00000000-0000-4000-8000-000000000001",
            numbering_policy="preserve",
        )
        | overrides
    )
    return write_workbook(period, {key: tuple(value) for key, value in (sheets or {}).items()})


def note(op="update", **values):
    return dict(op=op, note_id="n1", expected_revision="3") | values


def row(op="update", **values):
    return (
        dict(
            op=op,
            row_id="r1",
            expected_revision="3",
            note_id="n1",
            row_order="0",
            label="Base",
            formula_logic="1",
        )
        | values
    )


def mapping(op="update", **values):
    return (
        dict(
            op=op,
            mapping_id="m1",
            expected_revision="3",
            note_id="n1",
            account_code="0010002",
            mapping_type="closing",
        )
        | values
    )


def test_omissions_preserve_full_snapshot_and_unknown_config(snapshot):
    result = propose_workbook(content(snapshot), snapshot)
    assert result.errors == ()
    assert result.proposal is not None
    assert result.proposal.notes == snapshot.notes
    assert result.proposal.rows == snapshot.rows
    assert result.proposal.mappings == snapshot.mappings
    assert result.proposal.ledger_mode == "keep"
    assert result.proposal.ledger == ()


@pytest.mark.parametrize(
    "field,value",
    [
        ("base_revision", "2"),
        ("base_digest", "c" * 64),
        ("source_fingerprint", "c" * 64),
        ("year_id", "10"),
        ("company_id", "8"),
        ("numbering_policy", "renumber"),
    ],
)
def test_stale_wrong_scope_and_unsupported_policy_have_no_proposal(snapshot, field, value):
    result = propose_workbook(content(snapshot, **{field: value}), snapshot)
    assert result.errors
    assert result.proposal is None


def test_config_exact_patch_and_typed_note_fields(snapshot):
    result = propose_workbook(
        content(
            snapshot,
            {
                "Notes": [
                    note(
                        note_number="7",
                        note_title="Changed",
                        configuration_patch_json='{"new":9007199254740998}',
                    )
                ]
            },
        ),
        snapshot,
    )
    assert not result.errors
    (item,) = result.proposal.notes
    assert item.number == "7"
    assert item.title == "Changed"
    assert item.rows == ("r1",)
    assert item.configuration == '{"new":9007199254740998,"unknown":9007199254740999}'
    assert result.proposal.mappings == snapshot.mappings


@pytest.mark.parametrize(
    "record",
    [
        note(expected_revision="2"),
        note(note_id="foreign"),
        note(note_id="m1"),
        note(configuration_patch_json='{"statement":"IS"}'),
    ],
)
def test_invalid_retained_operation_rejects_whole_plan(snapshot, record):
    result = propose_workbook(content(snapshot, {"Notes": [record]}), snapshot)
    assert result.errors and result.proposal is None


def test_explicit_delete_requires_removing_dependencies_in_same_batch(snapshot):
    result = propose_workbook(content(snapshot, {"Notes": [note("delete")]}), snapshot)
    assert result.errors and result.proposal is None
    result = propose_workbook(
        content(
            snapshot,
            {
                "Notes": [note("delete")],
                "FormulaRows": [row("delete")],
                "Mappings": [mapping("delete")],
            },
        ),
        snapshot,
    )
    assert not result.errors
    assert result.proposal.notes == result.proposal.rows == result.proposal.mappings == ()


def test_cross_sheet_new_root_child_formula_mapping(snapshot):
    additions = [
        dict(
            op="add",
            note_id="temp:root",
            position="1",
            note_number="2",
            note_title="Root2",
            statement="BS",
            section="assets",
        ),
        dict(
            op="add",
            note_id="temp:root",
            subnote_id="temp:child",
            position="0",
            subnote_number="1",
            subnote_title="Child",
            statement="BS",
            section="assets",
        ),
    ]
    result = propose_workbook(
        content(
            snapshot,
            {
                "Notes": additions,
                "FormulaRows": [
                    row(
                        "add",
                        row_id="temp:row",
                        expected_revision="",
                        note_id="temp:root",
                        subnote_id="temp:child",
                        formula_logic='acct("0010002") + 9007199254740999',
                    )
                ],
                "Mappings": [
                    mapping(
                        "add",
                        mapping_id="temp:map",
                        expected_revision="",
                        note_id="temp:root",
                        subnote_id="temp:child",
                        mapping_type="debit",
                    )
                ],
            },
        ),
        snapshot,
    )
    assert not result.errors
    assert len(result.proposal.notes) == 3
    child = next(n for n in result.proposal.notes if n.id == "temp:child")
    assert child.parent == "temp:root" and child.rows == ("temp:row",)
    assert result.proposal.mappings[-1].note == "temp:child"


@pytest.mark.parametrize(
    "changes",
    [
        dict(statement="IS"),
        dict(note_number="1"),
        dict(
            note_id="n1",
            subnote_id="temp:c",
            subnote_number="1",
            subnote_title="Child",
            statement="IS",
        ),
    ],
)
def test_new_note_invalid_final_graph_has_no_proposal(snapshot, changes):
    item = (
        dict(
            op="add",
            note_id="temp:root",
            position="0",
            note_number="2",
            note_title="New",
            statement="BS",
            section="assets",
        )
        | changes
    )
    result = propose_workbook(content(snapshot, {"Notes": [item]}), snapshot)
    assert result.errors and result.proposal is None


@pytest.mark.parametrize(
    "changes",
    [
        dict(account_code="foreign"),
        dict(note_id="foreign"),
        dict(mapping_type="invented"),
        dict(note_id="n1", subnote_id="n1"),
    ],
)
def test_mapping_requires_account_kind_and_explicit_parent(snapshot, changes):
    result = propose_workbook(content(snapshot, {"Mappings": [mapping(**changes)]}), snapshot)
    assert result.errors and result.proposal is None


@pytest.mark.parametrize(
    "expression",
    [
        'eval("x")',
        'acct("foreign")',
        'acct("0010002","unknown")',
        "abs(1,2)",
        'sum("x")',
        'note("missing",0)',
        "row(0)",
        "row(0)+1",
        "row(0.5)",
        '"text"',
        "1+",
    ],
)
def test_unsafe_unresolved_or_cyclic_expression_rejects(snapshot, expression):
    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row(formula_logic=expression)]}), snapshot
    )
    assert result.errors and result.proposal is None


def test_unchanged_binding_survives_root_number_change_and_ignores_imported_json(snapshot):
    n2 = Note("n2", None, 1, "2", "Second", "BS", "assets", rows=("r2",))
    expression = 'note("1",0)'
    r2 = FormulaRow("r2", "n2", 0, "Reference", expression, bound(expression, Target("n1", "r1")))
    snapshot = replace(snapshot, notes=snapshot.notes + (n2,), rows=snapshot.rows + (r2,))
    result = propose_workbook(
        content(
            snapshot,
            {
                "Notes": [note(note_number="7")],
                "FormulaRows": [
                    row(
                        row_id="r2",
                        note_id="n2",
                        formula_logic=expression,
                        bindings_json='{"forged":"foreign"}',
                    )
                ],
            },
        ),
        snapshot,
    )
    assert not result.errors
    reference = next(r for r in result.proposal.rows if r.id == "r2")
    assert reference.binding.calls[0].target == Target("n1", "r1")


def test_removed_bound_target_does_not_silently_rebind_by_print_number(snapshot):
    n2 = Note("n2", None, 1, "2", "Second", "BS", "assets", rows=("r2",))
    expression = 'note("1",0)'
    r2 = FormulaRow("r2", "n2", 0, "Reference", expression, bound(expression, Target("n1", "r1")))
    snapshot = replace(snapshot, notes=snapshot.notes + (n2,), rows=snapshot.rows + (r2,))
    result = propose_workbook(content(snapshot, {"FormulaRows": [row("delete")]}), snapshot)
    assert result.errors and result.proposal is None


def test_late_invalid_row_cannot_return_partial_proposal(snapshot):
    result = propose_workbook(
        content(
            snapshot,
            {"Notes": [note(note_title="Changed")], "FormulaRows": [row(formula_logic="1+")]},
        ),
        snapshot,
    )
    assert result.errors and result.proposal is None
    assert snapshot.notes[0].title == "Root"


def test_missing_trusted_previous_binding_fails_closed(snapshot):
    snapshot = replace(snapshot, rows=(replace(snapshot.rows[0], binding=None),))
    result = propose_workbook(content(snapshot), snapshot)
    assert result.errors and result.proposal is None


def test_retained_sorting_metadata_survives_formula_update(snapshot):
    snapshot = replace(snapshot, rows=(replace(snapshot.rows[0], sorting_rule_id="retained-rule"),))
    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row(formula_logic="2")]}), snapshot
    )
    assert not result.errors
    assert result.proposal.rows[0].sorting_rule_id == "retained-rule"


def test_structural_blank_expression_is_not_a_zero_formula(snapshot):
    result = propose_workbook(content(snapshot, {"FormulaRows": [row(formula_logic="")]}), snapshot)
    assert not result.errors
    assert result.proposal.rows[0].expression == ""
    assert result.proposal.rows[0].binding is None


def test_local_reference_must_target_earlier_row(snapshot):
    snapshot = replace(
        snapshot, rows=snapshot.rows + (FormulaRow("r2", "n1", 1, "Later", "1", bound("1")),)
    )
    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row(formula_logic="row(1)")]}), snapshot
    )
    assert result.errors and result.proposal is None


def test_new_formula_can_resolve_explicit_subnote_address(snapshot):
    child = Note("child", "n1", 0, "1", "Child", "BS", "assets", rows=("r2",))
    snapshot = replace(
        snapshot,
        notes=snapshot.notes + (child,),
        rows=snapshot.rows + (FormulaRow("r2", "child", 0, "Value", "2", bound("2")),),
    )
    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row(formula_logic='subnote("1","1",0)')]}), snapshot
    )
    assert not result.errors
    assert result.proposal.rows[0].binding.calls[0].target == Target("child", "r2")


def test_cross_note_cycle_is_not_an_applicable_proposal(snapshot):
    n2 = Note("n2", None, 1, "2", "Second", "BS", "assets", rows=("r2",))
    r2 = FormulaRow(
        "r2", "n2", 0, "Reference", 'note("1",0)', bound('note("1",0)', Target("n1", "r1"))
    )
    snapshot = replace(snapshot, notes=snapshot.notes + (n2,), rows=snapshot.rows + (r2,))
    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row(formula_logic='note("2",0)')]}), snapshot
    )
    assert result.proposal is None
    assert {"formula_cycle", "note_cycle"} <= {e.code for e in result.errors}


def test_arithmetic_edit_preserves_existing_stable_call(snapshot):
    n2 = Note("n2", None, 1, "2", "Second", "BS", "assets", rows=("r2",))
    expression = 'note("1",0)'
    r2 = FormulaRow("r2", "n2", 0, "Reference", expression, bound(expression, Target("n1", "r1")))
    snapshot = replace(snapshot, notes=snapshot.notes + (n2,), rows=snapshot.rows + (r2,))
    result = propose_workbook(
        content(
            snapshot,
            {
                "Notes": [note(note_number="7")],
                "FormulaRows": [row(row_id="r2", note_id="n2", formula_logic=expression + " + 2")],
            },
        ),
        snapshot,
    )
    assert not result.errors
    assert result.proposal.rows[-1].binding.calls[0].target == Target("n1", "r1")


@pytest.mark.parametrize("kind", ["note", "row", "cross", "temporary"])
def test_invalid_trusted_identity_registry_is_not_accepted(snapshot, kind):
    if kind == "note":
        snapshot = replace(snapshot, notes=snapshot.notes * 2)
    elif kind == "row":
        snapshot = replace(snapshot, rows=snapshot.rows * 2)
    elif kind == "cross":
        snapshot = replace(snapshot, mappings=(replace(snapshot.mappings[0], id="r1"),))
    else:
        snapshot = replace(snapshot, notes=(replace(snapshot.notes[0], id="temp:retained"),))
    with pytest.raises(ValueError, match="trusted"):
        propose_workbook(content(snapshot), snapshot)


def test_keep_is_explicit_preservation_not_an_unvalidated_update(snapshot):
    result = propose_workbook(
        content(
            snapshot,
            {
                "Notes": [note("keep", note_title="ignored")],
                "FormulaRows": [row("keep", formula_logic="ignored")],
                "Mappings": [mapping("keep", mapping_type="ignored")],
            },
        ),
        snapshot,
    )
    assert not result.errors
    assert result.proposal.notes == snapshot.notes
    assert result.proposal.rows == snapshot.rows
    assert result.proposal.mappings == snapshot.mappings


def test_valid_local_dependency_and_unary_arithmetic(snapshot):
    result = propose_workbook(
        content(
            snapshot,
            {
                "FormulaRows": [
                    row(
                        "add",
                        row_id="temp:r2",
                        expected_revision="",
                        row_order="1",
                        formula_logic="-abs(row(0)) + sum(1,2)",
                    )
                ]
            },
        ),
        snapshot,
    )
    assert not result.errors
    assert result.proposal.rows[-1].binding.calls[0].target == Target("n1", "r1")


def test_revision_is_checked_even_on_keep(snapshot):
    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row("keep", expected_revision="2")]}), snapshot
    )
    assert result.errors and result.proposal is None


def test_duplicate_mapping_account_kind_is_explicitly_rejected(snapshot):
    result = propose_workbook(
        content(
            snapshot, {"Mappings": [mapping("add", mapping_id="temp:m", expected_revision="")]}
        ),
        snapshot,
    )
    assert any(e.code == "ambiguous_mapping" for e in result.errors)
    assert result.proposal is None


def test_excessive_json_nesting_returns_diagnostic_not_exception(snapshot):
    nested = '{"x":' * 1100 + "0" + "}" * 1100
    result = propose_workbook(
        content(snapshot, {"Notes": [note(configuration_patch_json=nested)]}), snapshot
    )
    assert result.errors and result.proposal is None


def test_child_cannot_move_under_itself(snapshot):
    child = Note("child", "n1", 0, "1", "Child", "BS", "assets")
    snapshot = replace(snapshot, notes=snapshot.notes + (child,))
    result = propose_workbook(
        content(
            snapshot, {"Notes": [note("move", note_id="child", subnote_id="child", position="0")]}
        ),
        snapshot,
    )
    assert result.errors and result.proposal is None


def test_child_parent_requires_explicit_move(snapshot):
    child = Note("child", "n1", 0, "1", "Child", "BS", "assets")
    snapshot = replace(snapshot, notes=snapshot.notes + (child,))
    result = propose_workbook(
        content(snapshot, {"Notes": [note(note_id="child", note_number="2")]}), snapshot
    )
    assert result.errors and result.proposal is None


@pytest.mark.parametrize(
    "sheet,record",
    [
        ("Notes", note(note_number="1" * 33)),
        ("Notes", note(note_title="x" * 513)),
        ("FormulaRows", row(label="x" * 513)),
    ],
)
def test_persistence_text_limits_rejected_in_preview(snapshot, sheet, record):
    result = propose_workbook(content(snapshot, {sheet: [record]}), snapshot)
    assert result.errors and result.proposal is None


@pytest.mark.parametrize("field", ["opening", "debit", "credit", "closing", "statement_balance"])
def test_review_acct_fields_match_real_engine(snapshot, field):
    from aram_backend.services.note_engine import _FIELDS

    result = propose_workbook(
        content(snapshot, {"FormulaRows": [row(formula_logic=f'acct("0010002","{field}")')]}),
        snapshot,
    )
    assert (result.proposal is not None) == (field in _FIELDS)
    if field not in _FIELDS:
        assert any(e.column == "formula_logic" for e in result.errors)


def test_review_note_evaluation_cycle_without_row_cycle(snapshot):
    # A0 -> B0 and B1 -> A1 form a DAG of rows but A -> B -> A
    # re-enters evaluate_note's stack because it evaluates a whole note at once.
    n2 = Note("n2", None, 1, "2", "Second", "BS", "assets", rows=("b0", "b1"))
    snapshot = replace(
        snapshot,
        notes=snapshot.notes + (n2,),
        rows=(
            FormulaRow(
                "r1", "n1", 0, "A0", 'note("2",0)', bound('note("2",0)', Target("n2", "b0"))
            ),
            FormulaRow("a1", "n1", 1, "A1", "1", bound("1")),
            FormulaRow("b0", "n2", 0, "B0", "1", bound("1")),
            FormulaRow(
                "b1", "n2", 1, "B1", 'note("1",1)', bound('note("1",1)', Target("n1", "a1"))
            ),
        ),
    )
    result = propose_workbook(content(snapshot), snapshot)
    assert result.proposal is None
    assert any(e.code == "note_cycle" for e in result.errors)


@pytest.fixture
def child_snapshot(snapshot):
    child = Note("child", "n1", 0, "1", "Child", "BS", "assets")
    n2 = Note("n2", None, 1, "2", "Second", "BS", "assets")
    return replace(snapshot, notes=snapshot.notes + (child, n2))


def test_review_delete_subnote_checks_base_parent(child_snapshot):
    result = propose_workbook(
        content(child_snapshot, {"Notes": [note("delete", note_id="n2", subnote_id="child")]}),
        child_snapshot,
    )
    assert result.proposal is None
    assert any(e.column == "note_id" and e.code == "base_parent" for e in result.errors)


@pytest.mark.parametrize(
    "sheet,record",
    [
        ("Mappings", mapping(note_id="child")),
        ("FormulaRows", row("move", note_id="child")),
    ],
)
def test_review_child_cannot_be_disguised_as_root_destination(child_snapshot, sheet, record):
    result = propose_workbook(content(child_snapshot, {sheet: [record]}), child_snapshot)
    assert result.proposal is None
    assert any(e.code == "parent_context" for e in result.errors)


@pytest.mark.parametrize(
    "field,value",
    [
        ("note_number", "999"),
        ("note_title", "Contradictory root"),
        ("statement", "IS"),
        ("section", "other"),
    ],
)
def test_review_subnote_root_context_must_match(child_snapshot, field, value):
    record = note(note_id="n1", subnote_id="child", subnote_title="Child", **{field: value})
    result = propose_workbook(content(child_snapshot, {"Notes": [record]}), child_snapshot)
    assert result.proposal is None
    assert any(e.column == field and e.code == "root_context" for e in result.errors)


@pytest.mark.parametrize("column", ["opening", "debit", "credit", "closing", "statement_balance"])
@pytest.mark.parametrize(
    "value,valid",
    [
        (str(-(2**63)), True),
        (str(2**63 - 1), True),
        (str(-(2**63) - 1), False),
        (str(2**63), False),
    ],
)
def test_review_bigint_storage_limits_and_coordinates(snapshot, column, value, valid):
    from decimal import Decimal

    ledger_row = dict(
        account_code="0010002",
        general_code="001",
        subsidiary_code="0002",
        fiscal_year="1404",
        opening="0",
        debit="0",
        credit="0",
        closing="0",
    ) | {column: value}
    result = propose_workbook(
        content(snapshot, {"Ledger": [ledger_row]}, ledger_mode="replace"), snapshot
    )
    assert (result.proposal is not None) == valid
    if valid:
        assert getattr(result.proposal.ledger[0], column) == Decimal(value)
    else:
        assert any(
            (e.sheet, e.row, e.column, e.code) == ("Ledger", 2, column, "money_range")
            for e in result.errors
        )


def test_review_note_cycle_is_reproduced_in_real_evaluator(session):
    from aram_backend.services.note_engine import NoteEngineError, evaluate_note
    from test_note_engine import _row
    from test_statement_build import _note, _setup

    year, _ = _setup(session)
    a = _note(session, year, "1", "A", "BS", "assets")
    b = _note(session, year, "2", "B", "BS", "assets")
    _row(session, a, 0, "A0", 'note("2",0)')
    _row(session, a, 1, "A1", "1")
    _row(session, b, 0, "B0", "1")
    _row(session, b, 1, "B1", 'note("1",1)')
    with pytest.raises(NoteEngineError, match="circular note reference"):
        evaluate_note(session, a.id)


def test_review_same_note_named_call_reenters_note_stack(snapshot):
    r2 = FormulaRow(
        "r2", "n1", 1, "Reference", 'note("1",0)', bound('note("1",0)', Target("n1", "r1"))
    )
    snapshot = replace(snapshot, rows=snapshot.rows + (r2,))
    result = propose_workbook(content(snapshot), snapshot)
    assert result.proposal is None
    assert any(e.code == "note_cycle" for e in result.errors)


def test_review_bigint_overflow_keeps_physical_coordinate_after_blank(snapshot):
    from io import BytesIO

    from openpyxl import load_workbook

    valid = dict(
        account_code="0010002",
        general_code="001",
        subsidiary_code="0002",
        fiscal_year="1404",
        opening="0",
        debit="0",
        credit="0",
        closing="0",
    )
    wire = content(
        snapshot, {"Ledger": [valid, valid | {"credit": str(2**63)}]}, ledger_mode="replace"
    )
    workbook = load_workbook(BytesIO(wire))
    workbook["Ledger"].insert_rows(3)
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    result = propose_workbook(output.getvalue(), snapshot)
    assert result.proposal is None
    assert any(
        (e.sheet, e.row, e.column, e.code) == ("Ledger", 4, "credit", "money_range")
        for e in result.errors
    )
