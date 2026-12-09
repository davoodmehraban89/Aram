"""Candidate stable formula binding core; not a persistence or cutover policy.

Printed addresses are resolved once into opaque note/row identities. Editing
arithmetic must not silently resolve an unchanged call against new print labels.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256

from aram_backend.domain.formula import (
    Binary,
    Call,
    FormulaError,
    Num,
    Str,
    Unary,
    evaluate,
    parse_formula,
)

Path = tuple[int, ...]


class BindingError(ValueError):
    pass


@dataclass(frozen=True)
class Address:
    kind: str
    root: str | None
    child: str | None
    order: int


@dataclass(frozen=True)
class Target:
    note: str
    row: str


@dataclass(frozen=True)
class CallBinding:
    path: Path
    call: Call
    target: Target


@dataclass(frozen=True)
class BoundFormula:
    expression: str
    digest: str
    calls: tuple[CallBinding, ...]


def _children(node: object) -> tuple[object, ...]:
    if isinstance(node, Binary):
        return (node.left, node.right)
    if isinstance(node, Unary):
        return (node.operand,)
    if isinstance(node, Call):
        return node.args
    return ()


def _order(node: object) -> int:
    if not isinstance(node, Num) or node.value < 0 or node.value != node.value.to_integral_value():
        raise BindingError("reference row order must be a nonnegative integer literal")
    return int(node.value)


def _text(node: object) -> str:
    if not isinstance(node, Str) or not node.value:
        raise BindingError("reference address must be a nonempty string literal")
    return node.value


def _address(call: Call) -> Address:
    if call.name == "row" and len(call.args) == 1:
        return Address("local", None, None, _order(call.args[0]))
    if call.name == "note" and len(call.args) == 2:
        # A hyphenated root remains a root, never an inferred parent/subnote.
        return Address("root", _text(call.args[0]), None, _order(call.args[1]))
    if call.name == "subnote" and len(call.args) == 3:
        return Address("subnote", _text(call.args[0]), _text(call.args[1]), _order(call.args[2]))
    raise BindingError("unsupported/dynamic reference signature")


def _calls(node: object, path: Path = ()) -> list[tuple[Path, Call]]:
    if isinstance(node, Call):
        if node.name in {"note", "subnote", "row"}:
            _address(node)
            return [(path, node)]
        if node.name not in {"acct", "sum", "abs"}:
            raise BindingError("unknown formula function")
    result = []
    for index, child in enumerate(_children(node)):
        result.extend(_calls(child, (*path, index)))
    return result


def verify(formula: BoundFormula) -> None:
    if formula.digest != sha256(formula.expression.encode()).hexdigest():
        raise BindingError("formula digest mismatch")
    calls = _calls(parse_formula(formula.expression))
    actual = {binding.path: binding for binding in formula.calls}
    if len(actual) != len(formula.calls) or len(calls) != len(actual):
        raise BindingError("missing/duplicate call binding")
    for path, call in calls:
        binding = actual.get(path)
        if (
            binding is None
            or binding.call != call
            or not binding.target.note
            or not binding.target.row
        ):
            raise BindingError("binding does not match expression call")


def bind_formula(
    expression: str,
    resolve: Callable[[Address], Target],
    validate_target: Callable[[Target], None],
    *,
    previous: BoundFormula | None = None,
    correspondence: Mapping[Path, Path] | None = None,
    rebind: frozenset[Path] = frozenset(),
) -> BoundFormula:
    """Preserve verified unchanged call bindings; ambiguity requires a decision.

    The target validator MUST check same-year active membership and row ownership.
    Correspondence maps a new call position to an old call position. Rebind is an
    explicit per-call request to resolve a current printable address anew. Neither
    is inferred from untrusted exported binding metadata.
    """
    ast = parse_formula(expression)
    calls = _calls(ast)
    old: dict[Path, CallBinding] = {}
    unchanged_ast = False
    if previous is not None:
        verify(previous)
        old = {binding.path: binding for binding in previous.calls}
        unchanged_ast = ast == parse_formula(previous.expression)
    correspondence = correspondence or {}
    current_paths = {path for path, _ in calls}
    if not (set(correspondence) | set(rebind)) <= current_paths or set(correspondence) & rebind:
        raise BindingError("invalid per-call decision")
    if len(set(correspondence.values())) != len(correspondence):
        raise BindingError("an old call cannot be claimed by multiple correspondences")
    result = []
    for path, call in calls:
        target = None
        if path in correspondence:
            retained = old.get(correspondence[path])
            if retained is None or retained.call != call:
                raise BindingError("correspondence requires an unchanged verified call")
            target = retained.target
        elif path not in rebind:
            if unchanged_ast:
                target = old[path].target
            else:
                candidates = {binding.target for binding in old.values() if binding.call == call}
                old_count = sum(binding.call == call for binding in old.values())
                new_count = sum(candidate == call for _, candidate in calls)
                if len(candidates) > 1 or (old_count and new_count > old_count):
                    raise BindingError("ambiguous unchanged call; choose correspondence or rebind")
                if candidates:
                    target = next(iter(candidates))
        if target is None:
            target = resolve(_address(call))
        validate_target(target)
        result.append(CallBinding(path, call, target))
    bound = BoundFormula(expression, sha256(expression.encode()).hexdigest(), tuple(result))
    verify(bound)
    return bound


def evaluate_bound(
    formula: BoundFormula,
    reference_value: Callable[[CallBinding], Decimal],
    ordinary_resolver: Callable[[str, tuple[object, ...]], Decimal],
) -> Decimal:
    """Evaluate the safe AST with verified stored targets, not printed addresses.

    Graph cycle/dependency checks, target existence and ledger provenance remain
    responsibilities of the workspace evaluator. This helper does not bypass them.
    """
    verify(formula)
    slots = {binding.path: index for index, binding in enumerate(formula.calls)}

    def rewrite(node: object, path: Path = ()) -> object:
        if path in slots:
            return Call("bound_value", (Str(str(slots[path])),))
        if isinstance(node, Binary):
            return Binary(node.op, rewrite(node.left, (*path, 0)), rewrite(node.right, (*path, 1)))
        if isinstance(node, Unary):
            return Unary(node.op, rewrite(node.operand, (*path, 0)))
        if isinstance(node, Call):
            return Call(
                node.name, tuple(rewrite(arg, (*path, i)) for i, arg in enumerate(node.args))
            )
        return node

    def resolver(name: str, args: tuple[object, ...]) -> Decimal:
        if name == "bound_value":
            return reference_value(formula.calls[int(str(args[0]))])
        return ordinary_resolver(name, args)

    try:
        return evaluate(rewrite(parse_formula(formula.expression)), resolver)
    except FormulaError as exc:
        raise BindingError(str(exc)) from exc


def store_binding(formula: BoundFormula) -> dict[str, object]:
    """Server persistence codec, never an authority for client-supplied targets."""
    verify(formula)
    return {
        "expression": formula.expression,
        "digest": formula.digest,
        "calls": [
            {"path": list(binding.path), "note": binding.target.note, "row": binding.target.row}
            for binding in formula.calls
        ],
    }


def load_binding(data: dict[str, object]) -> BoundFormula:
    expression, digest, stored = data.get("expression"), data.get("digest"), data.get("calls")
    if (
        not isinstance(expression, str)
        or not isinstance(digest, str)
        or not isinstance(stored, list)
    ):
        raise BindingError("invalid stored binding")
    calls = dict(_calls(parse_formula(expression)))
    result = []
    for item in stored:
        if not isinstance(item, dict) or not isinstance(item.get("path"), list):
            raise BindingError("invalid stored call")
        if any(type(index) is not int or index < 0 for index in item["path"]):
            raise BindingError("invalid stored call path")
        path = tuple(item["path"])
        note, row = item.get("note"), item.get("row")
        if path not in calls or not isinstance(note, str) or not isinstance(row, str):
            raise BindingError("invalid stored call target/path")
        result.append(CallBinding(path, calls[path], Target(note, row)))
    bound = BoundFormula(expression, digest, tuple(result))
    verify(bound)
    return bound
