"""Disclosure-note build wiring (booklet 3.1 §3 Q7; classification O).

Assembles the headcount (1-3) and tax-dispute (28-1) disclosures from documented
owner input via the pure domain contract in ``domain/disclosure_notes.py``. These
items are absent from the ledger; in real mode they require two-person-approved
ManualInput (fixture provenance is rejected by approve_year, ADR-043). Every row is
recorded in the hash-chained audit log; total identities are exposed for the gate.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.disclosure_notes import (
    HeadcountRow,
    HeadcountTable,
    TaxDisputeRow,
    TaxDisputeTable,
    headcount_table,
    tax_dispute_table,
)
from aram_backend.services.audit import append_entry


class DisclosureNotesBuildError(ValueError):
    """Raised when a disclosure note cannot be assembled safely."""


@dataclass(frozen=True)
class DisclosureNotesBuildResult:
    headcount: HeadcountTable
    tax_disputes: TaxDisputeTable


def build_disclosure_notes(
    session: Session,
    year_id: int,
    *,
    headcount_rows: tuple[HeadcountRow, ...],
    tax_rows: tuple[TaxDisputeRow, ...],
    actor: str = "",
) -> DisclosureNotesBuildResult:
    """Aggregate the disclosures and audit every documented owner row."""
    hc = headcount_table(list(headcount_rows))
    tx = tax_dispute_table(list(tax_rows))
    for r in headcount_rows:
        append_entry(
            session,
            action="headcount_row_applied",
            actor=actor,
            year_id=year_id,
            payload={"label": r.label, "current": r.current, "prior": r.prior},
        )
    for tr in tax_rows:
        append_entry(
            session,
            action="tax_dispute_row_applied",
            actor=actor,
            year_id=year_id,
            payload={"year": tr.year, "components": list(tr.components), "total_mr": tr.total_mr},
        )
    session.flush()
    return DisclosureNotesBuildResult(headcount=hc, tax_disputes=tx)


__all__ = [
    "DisclosureNotesBuildError",
    "DisclosureNotesBuildResult",
    "build_disclosure_notes",
]
