"""Pure domain rules for Aram (no I/O, no database).

This package holds the non-negotiable financial primitives mandated by the
executive booklet: Persian normalization (P-04), exact money (P-02), text codes
(P-03), the evidence-based account hierarchy (OD-01), and the blocking financial
controls (C-01..C-04). Every function here is deterministic and unit-testable
without a database (booklet section 4, domain layer).
"""

from aram_backend.domain.money import Rial, allocate_remainder, round_half_up
from aram_backend.domain.normalization import (
    decimal_from_cell,
    normalize_code,
    normalize_fa,
)

__all__ = [
    "normalize_fa",
    "normalize_code",
    "decimal_from_cell",
    "Rial",
    "round_half_up",
    "allocate_remainder",
]
