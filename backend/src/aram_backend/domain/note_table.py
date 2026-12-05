"""Note-table specification + cell sources (booklet 3 §3, B1-05; ADR-038/041).

A note table (kinds K1–K9) is a grid of cells, each with a *source*:

* ``L`` — ledger: the cell is an account total (million rial, display-rounded).
* ``D`` — derived: the cell is arithmetic over other cells of the same table
  (``=R{r}C{c}+R{r}C{c}`` style, evaluated safely, no eval).
* ``M`` — documented manual input: the cell is an owner/analyst figure (gas
  volume, overhead/project share, a nature-line allocation, …) supplied with
  evidence. The engine never invents an M value; an absent M input leaves the
  cell *undetermined* (None), which blocks note approval (§8 rule 13).

The layout and the account→cell mapping are pack data, never source code. This
module is pure domain: validation + the cell arithmetic. Persistence of manual
inputs and the two-person approval workflow are service/UI concerns (P5).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

TABLE_KINDS = frozenset({"K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9"})
CELL_SOURCES = frozenset({"L", "D", "M"})
_CELL_REF = re.compile(r"R(\d+)C(\d+)")
_DERIVED_TERM = re.compile(r"([+-]?)R(\d+)C(\d+)")


class NoteTableError(ValueError):
    """Raised when a note-table spec or derivation is invalid (never coerced)."""


@dataclass(frozen=True)
class CellSpec:
    """One note-table cell: position, source, and reference."""

    row: int
    col: int
    source: str
    ref: str


@dataclass(frozen=True)
class NoteTableSpec:
    """A note's table layout: kind + cells."""

    note_number: str
    kind: str
    cells: tuple[CellSpec, ...]

    def cell(self, row: int, col: int) -> CellSpec | None:
        return next((c for c in self.cells if c.row == row and c.col == col), None)


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise NoteTableError(msg)


def _parse_cell(raw: dict[str, Any]) -> CellSpec:
    _require(isinstance(raw, dict), "cell must be an object")
    row, col = raw.get("row"), raw.get("col")
    if (
        not isinstance(row, int)
        or not isinstance(col, int)
        or isinstance(row, bool)
        or isinstance(col, bool)
    ):
        raise NoteTableError("cell: row and col must be integers")
    _require(row >= 0 and col >= 0, "cell: row/col must be non-negative")
    source = str(raw.get("source", "")).strip()
    _require(source in CELL_SOURCES, f"cell R{row}C{col}: bad source {source!r}")
    ref = str(raw.get("ref", "")).strip()
    _require(bool(ref), f"cell R{row}C{col}: ref required")
    if source == "D":
        _validate_derived(ref, row, col)
    return CellSpec(row=row, col=col, source=source, ref=ref)


def _validate_derived(ref: str, row: int, col: int) -> None:
    """A derived ref is a signed sum of cell refs, e.g. ``R10C9+R11C9-R12C9``."""
    expr = ref.replace(" ", "")
    _require(bool(expr), f"cell R{row}C{col}: empty derived expression")
    pos = 0
    terms = list(_DERIVED_TERM.finditer(expr))
    _require(bool(terms), f"cell R{row}C{col}: derived expression has no cell terms")
    for m in terms:
        _require(m.start() == pos, f"cell R{row}C{col}: malformed derived expression {ref!r}")
        pos = m.end()
        if (int(m.group(2)), int(m.group(3))) == (row, col):
            raise NoteTableError(f"cell R{row}C{col}: derived expression references itself")
    _require(pos == len(expr), f"cell R{row}C{col}: trailing junk in derived expression {ref!r}")


def parse_note_table(raw: dict[str, Any]) -> NoteTableSpec:
    """Validate a note-table spec dict (raises NoteTableError)."""
    _require(isinstance(raw, dict), "note table must be an object")
    note_number = str(raw.get("note", "")).strip()
    _require(bool(note_number), "note table: note number required")
    kind = str(raw.get("kind", "")).strip()
    _require(kind in TABLE_KINDS, f"note {note_number}: kind {kind!r} not in {sorted(TABLE_KINDS)}")
    cells_raw = raw.get("cells", [])
    _require(isinstance(cells_raw, list), "note table: cells must be a list")
    cells = tuple(_parse_cell(c) for c in cells_raw)
    positions = [(c.row, c.col) for c in cells]
    _require(len(positions) == len(set(positions)), f"note {note_number}: duplicate cell position")
    return NoteTableSpec(note_number=note_number, kind=kind, cells=cells)


def build_note_table(
    spec: NoteTableSpec,
    ledger_mr: dict[str, int],
    manual: dict[str, int],
) -> dict[tuple[int, int], int | None]:
    """Compute every cell value (million rial / native unit) with provenance rules.

    ``ledger_mr`` maps an account ref -> display-rounded million-rial total;
    ``manual`` maps a manual key -> documented value. L cells read ledger, M cells
    read manual (absent -> None, undetermined), D cells sum referenced cells
    (any None operand -> None). No value is ever invented.
    """
    values: dict[tuple[int, int], int | None] = {}
    # Resolve L and M first.
    for c in spec.cells:
        if c.source == "L":
            values[(c.row, c.col)] = ledger_mr.get(c.ref)
        elif c.source == "M":
            values[(c.row, c.col)] = manual.get(c.ref)
    # Resolve D iteratively (a derived cell may depend on another derived cell).
    pending = [c for c in spec.cells if c.source == "D"]
    while pending:
        progressed = False
        still: list[CellSpec] = []
        for c in pending:
            terms = list(_DERIVED_TERM.finditer(c.ref.replace(" ", "")))
            operands = [values.get((int(m.group(2)), int(m.group(3)))) for m in terms]
            if any(o is None for o in operands) and any(
                (int(m.group(2)), int(m.group(3))) not in values for m in terms
            ):
                still.append(c)  # an operand is not computed yet
                continue
            if any(o is None for o in operands):
                values[(c.row, c.col)] = None  # undetermined operand
            else:
                total = 0
                for m, o in zip(terms, operands, strict=True):
                    sign = -1 if m.group(1) == "-" else 1
                    total += sign * int(o)  # type: ignore[arg-type]
                values[(c.row, c.col)] = total
            progressed = True
        if not progressed:
            raise NoteTableError(
                f"note {spec.note_number}: derived cells form a cycle or reference missing cells"
            )
        pending = still
    return values


__all__ = [
    "NoteTableError",
    "CellSpec",
    "NoteTableSpec",
    "parse_note_table",
    "build_note_table",
    "TABLE_KINDS",
    "CELL_SOURCES",
]
