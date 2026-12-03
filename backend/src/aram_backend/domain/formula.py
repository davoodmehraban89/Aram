"""Safe note formula grammar (Phase 3, ADR-020, P-05: no eval/exec).

A hand-written tokenizer + recursive-descent parser produces a whitelisted AST
that is evaluated with exact Decimal. Unknown tokens/functions fail closed.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, DivisionByZero, InvalidOperation

_ZERO = Decimal(0)


class FormulaError(ValueError):
    """Raised when a formula cannot be parsed or evaluated safely."""


# --------------------------------------------------------------------------- AST
@dataclass(frozen=True)
class Num:
    value: Decimal


@dataclass(frozen=True)
class Str:
    value: str


@dataclass(frozen=True)
class Unary:
    op: str
    operand: object


@dataclass(frozen=True)
class Binary:
    op: str
    left: object
    right: object


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[object, ...]


# ------------------------------------------------------------------- tokenizer
_TOKEN_RE = re.compile(
    r"""
    (?P<NUMBER>\d+(?:\.\d+)?)
  | (?P<STRING>"[^"]*")
  | (?P<IDENT>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<OP>[+\-*/(),])
  | (?P<WS>\s+)
    """,
    re.VERBOSE,
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(text):
        match = _TOKEN_RE.match(text, pos)
        if match is None:
            raise FormulaError(f"illegal character at position {pos}: {text[pos]!r}")
        kind = match.lastgroup
        value = match.group()
        pos = match.end()
        if kind == "WS":
            continue
        assert kind is not None
        tokens.append((kind, value))
    return tokens


# ---------------------------------------------------------------------- parser
class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self._tokens = tokens
        self._pos = 0

    def _peek(self) -> tuple[str, str] | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _next(self) -> tuple[str, str]:
        token = self._peek()
        if token is None:
            raise FormulaError("unexpected end of formula")
        self._pos += 1
        return token

    def _peek_value(self) -> str | None:
        token = self._peek()
        return token[1] if token is not None else None

    def parse(self) -> object:
        node = self._expr()
        if self._peek() is not None:
            raise FormulaError(f"unexpected token {self._peek_value()!r}")
        return node

    def _expr(self) -> object:
        node = self._term()
        while self._peek_value() in ("+", "-"):
            op = self._next()[1]
            node = Binary(op, node, self._term())
        return node

    def _term(self) -> object:
        node = self._factor()
        while self._peek_value() in ("*", "/"):
            op = self._next()[1]
            node = Binary(op, node, self._factor())
        return node

    def _factor(self) -> object:
        token = self._peek()
        if token is None:
            raise FormulaError("unexpected end of formula")
        kind, value = token
        if value in ("+", "-"):
            self._next()
            return Unary(value, self._factor())
        if value == "(":
            self._next()
            node = self._expr()
            if self._next()[1] != ")":
                raise FormulaError("expected ')'")
            return node
        if kind == "NUMBER":
            self._next()
            return Num(Decimal(value))
        if kind == "STRING":
            self._next()
            return Str(value[1:-1])
        if kind == "IDENT":
            self._next()
            if self._peek_value() != "(":
                raise FormulaError(f"unknown name {value!r}; only function calls are allowed")
            self._next()  # consume '('
            args: list[object] = []
            if self._peek_value() not in (None, ")"):
                args.append(self._expr())
                while self._peek_value() == ",":
                    self._next()
                    args.append(self._expr())
            if self._next()[1] != ")":
                raise FormulaError("expected ')' after arguments")
            return Call(value, tuple(args))
        raise FormulaError(f"unexpected token {value!r}")


def parse_formula(text: str) -> object:
    if not text or not text.strip():
        raise FormulaError("formula is empty")
    return _Parser(_tokenize(text)).parse()


# -------------------------------------------------------------------- evaluator
Resolver = Callable[[str, tuple[object, ...]], Decimal]


def evaluate(node: object, resolver: Resolver) -> Decimal:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Unary):
        operand = evaluate(node.operand, resolver)
        return -operand if node.op == "-" else operand
    if isinstance(node, Binary):
        left = evaluate(node.left, resolver)
        right = evaluate(node.right, resolver)
        if node.op == "+":
            return left + right
        if node.op == "-":
            return left - right
        if node.op == "*":
            return left * right
        if node.op == "/":
            if right == _ZERO:
                raise FormulaError("division by zero")
            try:
                return left / right
            except (DivisionByZero, InvalidOperation) as exc:
                raise FormulaError("division is not exact") from exc
        raise FormulaError(f"unknown operator {node.op!r}")
    if isinstance(node, Call):
        args = tuple(
            arg.value if isinstance(arg, Str) else evaluate(arg, resolver) for arg in node.args
        )
        return resolver(node.name, args)
    raise FormulaError(f"unsupported node {type(node).__name__}")


def eval_formula(text: str, resolver: Resolver) -> Decimal:
    return evaluate(parse_formula(text), resolver)


__all__ = [
    "FormulaError",
    "parse_formula",
    "evaluate",
    "eval_formula",
    "Num",
    "Str",
    "Unary",
    "Binary",
    "Call",
]
