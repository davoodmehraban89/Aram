"""Multi-period restatement set + three-column presentation (B1-04; ADR-038/040).

The official statements present three amount columns per note (booklet 3 §3):

* ``current``           — the reporting period (e.g. 1404), built from its ledger.
* ``prior_restatement`` — the prior period *restated* (e.g. 1403 restated).
* ``prior_opening``     — the prior period *as reported* (the opening basis).

A :class:`RestatementSet` is the documented bridge from the prior-as-reported
figures to the prior-restated figures: per-note signed million-rial deltas, each
with a reason and an evidence citation. Restatement amounts are owner/analyst
input (they are absent from every ledger — measured in `docs/analysis/`); they are
recorded as documented manual input, never estimated (§8 rules 11/13). The engine
applies them arithmetically; it never guesses a restatement.

This module is pure domain: validation + the column arithmetic, no persistence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

STATEMENT_TYPES = frozenset({"BS", "IS", "CF", "EQ"})
COLUMNS = ("current", "prior_restatement", "prior_opening")


class RestatementError(ValueError):
    """Raised when a restatement set is structurally invalid (never coerced)."""


@dataclass(frozen=True)
class RestatementEntry:
    """One note's restatement delta: prior_restatement − prior_opening (MR)."""

    note_number: str
    statement: str
    amount_mr: int
    reason: str
    evidence: str


@dataclass(frozen=True)
class RestatementSet:
    """The documented restatement of a prior period."""

    year: int
    entries: tuple[RestatementEntry, ...] = ()

    def delta_for(self, note_number: str, statement: str) -> int:
        return sum(
            e.amount_mr
            for e in self.entries
            if e.note_number == note_number and e.statement == statement
        )


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RestatementError(msg)


def _parse_entry(raw: dict[str, Any]) -> RestatementEntry:
    _require(isinstance(raw, dict), "restatement entry must be an object")
    note_number = str(raw.get("note", "")).strip()
    _require(bool(note_number), "restatement: note number required")
    statement = str(raw.get("statement", "")).strip()
    _require(statement in STATEMENT_TYPES, f"restatement: bad statement {statement!r}")
    amount = raw.get("amount_mr")
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise RestatementError("restatement: amount_mr must be an integer")
    reason = str(raw.get("reason", "")).strip()
    evidence = str(raw.get("evidence", "")).strip()
    _require(bool(reason), f"restatement {note_number}: reason required")
    _require(bool(evidence), f"restatement {note_number}: evidence citation required")
    return RestatementEntry(note_number, statement, amount, reason, evidence)


def parse_restatement_set(raw: dict[str, Any]) -> RestatementSet:
    """Validate a restatement-set dict (raises RestatementError)."""
    _require(isinstance(raw, dict), "restatement set must be an object")
    year = raw.get("year")
    if not isinstance(year, int) or isinstance(year, bool):
        raise RestatementError("restatement: year must be an integer")
    entries_raw = raw.get("entries", [])
    _require(isinstance(entries_raw, list), "restatement: entries must be a list")
    entries = tuple(_parse_entry(e) for e in entries_raw)
    return RestatementSet(year=year, entries=entries)


def three_column(
    current: dict[str, int],
    prior: dict[str, int],
    restatement: RestatementSet,
    statement: str,
) -> dict[str, dict[str, int | None]]:
    """Combine current + prior totals with the restatement into three columns.

    ``current``/``prior`` map note_number -> million-rial total. For each note in
    either period: ``prior_opening`` is the prior as-reported total,
    ``prior_restatement`` = prior_opening + the documented delta, and ``current``
    is the reporting-period total (None when the note is absent that period).
    """
    _require(statement in STATEMENT_TYPES, f"three_column: bad statement {statement!r}")
    notes = sorted(set(current) | set(prior))
    out: dict[str, dict[str, int | None]] = {}
    for note in notes:
        opening = prior.get(note)
        restated = None if opening is None else opening + restatement.delta_for(note, statement)
        out[note] = {
            "current": current.get(note),
            "prior_restatement": restated,
            "prior_opening": opening,
        }
    return out


__all__ = [
    "RestatementError",
    "RestatementEntry",
    "RestatementSet",
    "parse_restatement_set",
    "three_column",
    "STATEMENT_TYPES",
    "COLUMNS",
]
