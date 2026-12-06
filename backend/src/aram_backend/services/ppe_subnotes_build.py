"""PPE sub-note build wiring (booklet 3.1 §3 Q7; classification O).

Assembles the warehouse-capital (10-13) and legal-ownership (10-11) disclosures
from documented owner input via the pure domain contract in ``domain/ppe_subnotes.py``.
These breakdowns are absent from the ledger; in real mode they require two-person
ManualInput (fixture provenance rejected by approve_year, ADR-043). Every region is
recorded in the hash-chained audit log; total identities are exposed for the gate.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.ppe_subnotes import (
    OwnershipRow,
    WarehouseRegion,
    WarehouseTable,
    ownership_total,
    warehouse_table,
)
from aram_backend.services.audit import append_entry


class PPESubnotesBuildError(ValueError):
    """Raised when a PPE sub-note cannot be assembled safely."""


@dataclass(frozen=True)
class PPESubnotesBuildResult:
    warehouse: WarehouseTable
    ownership_current: float
    ownership_prior: float


def build_ppe_subnotes(
    session: Session,
    year_id: int,
    *,
    regions: tuple[WarehouseRegion, ...],
    transit_current: int,
    transit_prior: int,
    ownership_rows: tuple[OwnershipRow, ...],
    actor: str = "",
) -> PPESubnotesBuildResult:
    """Aggregate the PPE sub-notes and audit every documented owner row."""
    wh = warehouse_table(list(regions), transit_current, transit_prior)
    oc, op = ownership_total(list(ownership_rows))
    for r in regions:
        append_entry(
            session,
            action="warehouse_region_applied",
            actor=actor,
            year_id=year_id,
            payload={"code": r.code, "current": r.current, "prior": r.prior},
        )
    session.flush()
    return PPESubnotesBuildResult(warehouse=wh, ownership_current=oc, ownership_prior=op)


__all__ = ["PPESubnotesBuildError", "PPESubnotesBuildResult", "build_ppe_subnotes"]
