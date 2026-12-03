"""Exact money: scaled-integer storage, Decimal in Python (P-02, D-03, OD-03).

No float ever touches persistence. Amounts are stored as scaled integers in a
``BIGINT`` column and exposed as :class:`~decimal.Decimal`. The scale is fixed at
0 (full rial) because a read-only probe of the canonical 1404 ledger found zero
fractional-rial cells; this is recorded in ADR-012. Rounding happens only in the
display/output layer through :func:`round_half_up`, and the rounding difference
between rows and their total is allocated by the largest-remainder method
(:func:`allocate_remainder`) so displayed rows always sum to the displayed total.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import BigInteger
from sqlalchemy.engine.interfaces import Dialect
from sqlalchemy.types import TypeDecorator

#: Integer rial; evidence-based (ADR-012). 10**0 == 1.
RIAL_SCALE = 0
_FACTOR: int = 10**RIAL_SCALE


class Rial(TypeDecorator[Decimal]):
    """Store a Decimal rial amount as an exact scaled integer (P-02).

    Works identically on SQLite and PostgreSQL (``BIGINT``). Accepts Decimal,
    int, or exact numeric text; rejects float and fractional rial loudly (P-09)
    so no silent rounding can occur on the way into the database.
    """

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> int | None:
        if value is None:
            return None
        if isinstance(value, float):
            raise TypeError("float is forbidden for money (P-02); pass Decimal")
        if isinstance(value, Decimal):
            number = value
        elif isinstance(value, int):
            number = Decimal(value)
        elif isinstance(value, str):
            number = Decimal(value)
        else:
            raise TypeError(f"unsupported money type: {type(value).__name__}")
        if not number.is_finite():
            raise ValueError("money must be finite")
        scaled = number * _FACTOR
        if scaled != scaled.to_integral_value():
            raise ValueError(
                f"fractional rial is not representable at scale {RIAL_SCALE}: {number}"
            )
        return int(scaled)

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        if value is None:
            return None
        return Decimal(int(value)) / Decimal(_FACTOR)


def round_half_up(value: Decimal, places: int = 0) -> Decimal:
    """The single central rounding rule: half-up (OD-03), output layer only."""
    quantum = Decimal(1).scaleb(-places)
    return value.quantize(quantum, rounding=ROUND_HALF_UP)


def allocate_remainder(values: list[Decimal], total: Decimal, places: int = 0) -> list[Decimal]:
    """Round rows so they sum exactly to the rounded total (largest remainder).

    Deterministic and stable: rows are adjusted in order of their rounding
    error, ties broken by original index. Guarantees
    ``sum(result) == round_half_up(total, places)``.
    """
    if not values:
        return []
    quantum = Decimal(1).scaleb(-places)
    rounded = [round_half_up(v, places) for v in values]
    target = round_half_up(total, places)
    diff = target - sum(rounded)
    if diff == 0:
        return rounded
    steps = int(diff / quantum)
    errors = [v - r for v, r in zip(values, rounded, strict=True)]
    order = sorted(range(len(values)), key=lambda i: (errors[i], -i), reverse=steps > 0)
    result = list(rounded)
    sign = 1 if steps > 0 else -1
    for k in range(abs(steps)):
        result[order[k % len(order)]] += sign * quantum
    return result


__all__ = ["Rial", "RIAL_SCALE", "round_half_up", "allocate_remainder"]
