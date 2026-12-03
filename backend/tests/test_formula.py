"""Phase 3: safe formula grammar (ADR-020) — parsing, evaluation, and safety."""

from __future__ import annotations

from decimal import Decimal

import pytest

from aram_backend.domain.formula import FormulaError, eval_formula


def _resolver(name, args):
    if name == "acct":
        return Decimal(100)
    if name == "sum":
        return sum((Decimal(a) for a in args), Decimal(0))
    if name == "abs":
        return abs(Decimal(args[0]))
    if name == "row":
        return Decimal(int(args[0])) * 10
    raise FormulaError(f"unknown function {name}")


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("1 + 2 * 3", Decimal(7)),
        ("(1 + 2) * 3", Decimal(9)),
        ("-5 + 3", Decimal(-2)),
        ("1.5 + 2.5", Decimal(4)),
        ("10 / 2", Decimal(5)),
        ("sum(1, 2, 3)", Decimal(6)),
        ("abs(-5)", Decimal(5)),
        ('acct("148348")', Decimal(100)),
        ("row(3)", Decimal(30)),
        ('sum(acct("148348"), 5)', Decimal(105)),
    ],
)
def test_evaluates(formula, expected):
    assert eval_formula(formula, _resolver) == expected


@pytest.mark.parametrize(
    "formula",
    [
        "",
        "   ",
        "1 @ 2",
        "foo",
        "1 +",
        "(1 + 2",
        "1 / 0",
        "__import__('os')",
        'acct("x"); import os',
        "1 .. 2",
    ],
)
def test_rejects_unsafe_or_invalid(formula):
    with pytest.raises(FormulaError):
        eval_formula(formula, _resolver)


def test_unknown_function_fails_closed():
    with pytest.raises(FormulaError):
        eval_formula('evil("x")', _resolver)


def test_string_literal_passed_to_resolver():
    seen = {}

    def resolver(name, args):
        seen["name"] = name
        seen["args"] = args
        return Decimal(0)

    eval_formula('acct("148348", "debit")', resolver)
    assert seen["name"] == "acct"
    assert seen["args"] == ("148348", "debit")
