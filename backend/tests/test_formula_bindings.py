from dataclasses import replace
from decimal import Decimal

import pytest

from aram_backend.domain.formula_bindings import (
    Address,
    BindingError,
    Target,
    bind_formula,
    evaluate_bound,
    verify,
)


def test_unchanged_call_survives_changed_arithmetic_and_printed_address_resolution():
    old_target = Target("logical-old", "row-old")
    new_target = Target("logical-new", "row-new")
    before = bind_formula('note("8", 0)', lambda _: old_target, lambda _: None)
    after = bind_formula('2 + note("8", 0)', lambda _: new_target, lambda _: None, previous=before)
    assert after.calls[0].target == old_target
    assert evaluate_bound(
        after,
        lambda binding: Decimal(100) if binding.target == old_target else Decimal(900),
        lambda *_: Decimal(0),
    ) == Decimal(102)
    rebound = bind_formula(
        after.expression,
        lambda _: new_target,
        lambda _: None,
        previous=before,
        rebind=frozenset({(1,)}),
    )
    assert rebound.calls[0].target == new_target
    assert before.calls[0].target == old_target


def test_qualified_subnote_is_distinct_from_a_hyphenated_root():
    seen = []

    def resolve(address):
        seen.append(address)
        return Target("root" if address.kind == "root" else "sub", "row")

    bound = bind_formula('note("7-1", 0) + subnote("7", "1", 0)', resolve, lambda _: None)
    assert seen == [Address("root", "7-1", None, 0), Address("subnote", "7", "1", 0)]
    assert bound.calls[0].target != bound.calls[1].target


@pytest.mark.parametrize(
    "expression",
    [
        "row(1+1)",
        "row(-1)",
        "row(1.5)",
        'note("", 0)',
        'note("8", row(0))',
        'subnote("7", 1, 0)',
        'exec("x")',
        'bound_value("0")',
        'note("8")',
    ],
)
def test_dynamic_or_invalid_address_is_not_silently_bound(expression):
    with pytest.raises(BindingError):
        bind_formula(expression, lambda _: Target("n", "r"), lambda _: None)


def test_added_identical_call_requires_explicit_correspondence_or_rebind():
    old_target = Target("old", "r")
    new_target = Target("new", "r")
    before = bind_formula('note("8",0)', lambda _: old_target, lambda _: None)
    expression = 'note("8",0) + note("8",0)'
    with pytest.raises(BindingError, match="ambiguous"):
        bind_formula(expression, lambda _: new_target, lambda _: None, previous=before)
    after = bind_formula(
        expression,
        lambda _: new_target,
        lambda _: None,
        previous=before,
        correspondence={(0,): ()},
        rebind=frozenset({(1,)}),
    )
    assert [b.target for b in after.calls] == [old_target, new_target]


def test_ambiguous_identical_calls_do_not_silently_switch_targets_on_edit():
    first = Target("first", "r")
    second = Target("second", "r")
    before = bind_formula('note("8",0) + note("8",0)', lambda _: first, lambda _: None)
    before = replace(before, calls=(before.calls[0], replace(before.calls[1], target=second)))
    verify(before)
    unchanged = bind_formula(
        'note("8", 0)+note("8", 0)', lambda _: Target("wrong", "r"), lambda _: None, previous=before
    )
    assert [b.target for b in unchanged.calls] == [first, second]
    with pytest.raises(BindingError, match="ambiguous"):
        bind_formula(
            '2 * (note("8",0) + note("8",0))', lambda _: first, lambda _: None, previous=before
        )
    after = bind_formula(
        '2 * (note("8",0) + note("8",0))',
        lambda _: first,
        lambda _: None,
        previous=before,
        correspondence={(1, 0): (0,), (1, 1): (1,)},
    )
    assert [b.target for b in after.calls] == [first, second]


def test_binding_digest_paths_and_calls_are_verified_before_evaluation():
    bound = bind_formula("row(0)", lambda _: Target("n", "r"), lambda _: None)
    for bad in [
        replace(bound, digest="bad"),
        replace(bound, expression="row(1)"),
        replace(bound, calls=()),
        replace(bound, calls=bound.calls * 2),
        replace(bound, calls=(replace(bound.calls[0], path=(9,)),)),
    ]:
        with pytest.raises(BindingError):
            verify(bad)


def test_all_retained_targets_are_revalidated_not_just_new_resolutions():
    before = bind_formula("row(0)", lambda _: Target("n", "r"), lambda _: None)

    def refused(_):
        raise BindingError("deleted/foreign row")

    with pytest.raises(BindingError, match="deleted/foreign"):
        bind_formula("row(0) + 1", lambda _: Target("other", "r"), refused, previous=before)


@pytest.mark.parametrize(
    "decisions",
    [
        {"correspondence": {(9,): ()}},
        {"rebind": frozenset({(9,)})},
        {"correspondence": {(): ()}, "rebind": frozenset({()})},
        {"correspondence": {(): (9,)}},
    ],
)
def test_invalid_per_call_decisions_rejected(decisions):
    before = bind_formula("row(0)", lambda _: Target("n", "r"), lambda _: None)
    with pytest.raises(BindingError):
        bind_formula(
            "row(0)", lambda _: Target("n", "r"), lambda _: None, previous=before, **decisions
        )
