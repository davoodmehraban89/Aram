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
    """The documented restatement of a prior period.

    ``provenance`` defaults to ``owner_document`` (real evidence). The golden/demo
    transcription uses ``official_workbook_fixture`` (TEST/DEMO only); a real year
    requires real owner restatement evidence (Q2/Q3).
    """

    year: int
    entries: tuple[RestatementEntry, ...] = ()
    provenance: str = "owner_document"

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
    provenance = str(raw.get("provenance", "owner_document")).strip()
    _require(bool(provenance), "restatement: provenance required")
    return RestatementSet(year=year, entries=entries, provenance=provenance)


def three_column(
    current: dict[str, int],
    prior: dict[str, int],
    restatement: RestatementSet,
    statement: str,
    *,
    opening: dict[str, int] | None = None,
) -> dict[str, dict[str, int | None]]:
    """Combine current + prior totals with the restatement into three columns.

    ``current``/``prior`` map note_number -> million-rial total (``prior`` is the
    prior period's own ledger build). Two modes:

    * **Legacy** (``opening is None``): ``prior_opening`` is the prior as-reported
      build and ``prior_restatement`` = that + the documented delta.
    * **Imported opening** (Q3, ``opening`` provided): ``prior_opening`` is the
      documented opening-basis import (the prior-prior period as re-presented,
      e.g. official 1402 restated), independent of the prior ledger build;
      ``prior_restatement`` = the prior ledger build + the documented delta. A
      note established by the opening import but absent from the prior build
      rests on a zero base (its restated value is the delta alone). This keeps the
      two comparative columns on their correct, separate bases (booklet 3.1 §3 Q3).

    ``current`` is the reporting-period total (None when absent that period).
    """
    _require(statement in STATEMENT_TYPES, f"three_column: bad statement {statement!r}")
    if opening is None:
        notes = sorted(set(current) | set(prior))
        out: dict[str, dict[str, int | None]] = {}
        for note in notes:
            opening_val = prior.get(note)
            restated = (
                None
                if opening_val is None
                else opening_val + restatement.delta_for(note, statement)
            )
            out[note] = {
                "current": current.get(note),
                "prior_restatement": restated,
                "prior_opening": opening_val,
            }
        return out
    notes = sorted(set(current) | set(prior) | set(opening))
    out = {}
    for note in notes:
        base = prior.get(note)
        restated = (base if base is not None else 0) + restatement.delta_for(note, statement)
        out[note] = {
            "current": current.get(note),
            "prior_restatement": restated,
            "prior_opening": opening.get(note),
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
