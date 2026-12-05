"""Prior-statement opening import (booklet 3.1 §3 Q3; ADR-040/042).

The third column of the official presentation — ``prior_opening`` — is the
opening basis of the comparative period: the prior-prior year-end *as
re-presented* in the current report (e.g. for a 1404 report, the 1402/12/29
balances restated per official note 22). It is NOT the prior period's own ledger
build (that bases the ``prior_restatement`` column). The opening figures are
owner/analyst data absent from the reporting-period ledger; they enter only as a
documented import with a reason + evidence citation per note (§8 rules 11/13).

This module is pure domain: validation + a per-statement note->MR mapping. The
golden/demo import is transcribed from the official workbook
(``provenance = official_workbook_fixture``, TEST/DEMO only); a real year requires
real owner evidence. The engine never invents an opening balance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aram_backend.domain.restatement import STATEMENT_TYPES


class PriorStatementError(ValueError):
    """Raised when a prior-statement import is structurally invalid."""


@dataclass(frozen=True)
class PriorStatementLine:
    """One note's opening-basis value (signed million rial) with provenance."""

    note_number: str
    statement: str
    value_mr: int
    reason: str
    evidence: str


@dataclass(frozen=True)
class PriorStatementImport:
    """The documented opening-basis import for a comparative period."""

    year: int
    provenance: str
    lines: tuple[PriorStatementLine, ...] = ()

    def column(self, statement: str) -> dict[str, int]:
        """note_number -> opening MR for one statement type."""
        return {
            line.note_number: line.value_mr for line in self.lines if line.statement == statement
        }


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise PriorStatementError(msg)


def _parse_line(raw: dict[str, Any]) -> PriorStatementLine:
    _require(isinstance(raw, dict), "prior-statement line must be an object")
    note_number = str(raw.get("note", "")).strip()
    _require(bool(note_number), "prior-statement: note number required")
    statement = str(raw.get("statement", "")).strip()
    _require(statement in STATEMENT_TYPES, f"prior-statement: bad statement {statement!r}")
    value = raw.get("value_mr")
    if not isinstance(value, int) or isinstance(value, bool):
        raise PriorStatementError("prior-statement: value_mr must be an integer")
    reason = str(raw.get("reason", "")).strip()
    evidence = str(raw.get("evidence", "")).strip()
    _require(bool(reason), f"prior-statement {note_number}: reason required")
    _require(bool(evidence), f"prior-statement {note_number}: evidence citation required")
    return PriorStatementLine(note_number, statement, value, reason, evidence)


def parse_prior_statement_import(raw: dict[str, Any]) -> PriorStatementImport:
    """Validate a prior-statement import dict (raises PriorStatementError)."""
    _require(isinstance(raw, dict), "prior-statement import must be an object")
    year = raw.get("year")
    if not isinstance(year, int) or isinstance(year, bool):
        raise PriorStatementError("prior-statement: year must be an integer")
    provenance = str(raw.get("provenance", "owner_document")).strip()
    _require(bool(provenance), "prior-statement: provenance required")
    lines_raw = raw.get("lines", [])
    _require(isinstance(lines_raw, list), "prior-statement: lines must be a list")
    lines = tuple(_parse_line(line) for line in lines_raw)
    return PriorStatementImport(year=year, provenance=provenance, lines=lines)


__all__ = [
    "PriorStatementError",
    "PriorStatementLine",
    "PriorStatementImport",
    "parse_prior_statement_import",
]
