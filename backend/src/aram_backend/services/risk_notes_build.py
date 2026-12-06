"""Financial-risk notes build wiring (booklet 3.1 §3 Q7).

Assembles the liquidity maturity (25-5) and credit-risk (25-4) disclosures from
documented per-row amounts via the pure domain contract in ``domain/risk_notes.py``.
Every row enters only as documented input (§8 rules 11/13) and is recorded in the
hash-chained audit log. Maturity identities and credit totals are exposed for the
approval gate. The engine never invents an amount.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.risk_notes import (
    CreditRiskRow,
    CreditRiskTotals,
    MaturityRow,
    MaturityTable,
    aggregate_credit,
    maturity_table,
)
from aram_backend.services.audit import append_entry


class RiskNotesBuildError(ValueError):
    """Raised when a risk note cannot be assembled safely."""


@dataclass(frozen=True)
class RiskNotesBuildResult:
    maturity: MaturityTable
    credit_totals: CreditRiskTotals


def build_risk_notes(
    session: Session,
    year_id: int,
    *,
    maturity_rows: tuple[MaturityRow, ...],
    credit_rows: tuple[CreditRiskRow, ...],
    actor: str = "",
) -> RiskNotesBuildResult:
    """Aggregate the risk disclosures and audit every documented row."""
    table = maturity_table(list(maturity_rows))
    credit = aggregate_credit(list(credit_rows))
    for r in maturity_rows:
        append_entry(
            session,
            action="liquidity_row_applied",
            actor=actor,
            year_id=year_id,
            payload={"label": r.label, "buckets": list(r.buckets), "total_mr": r.total_mr},
        )
    for cr in credit_rows:
        append_entry(
            session,
            action="credit_risk_row_applied",
            actor=actor,
            year_id=year_id,
            payload={"code": cr.code, "total_mr": cr.total_mr, "past_due_mr": cr.past_due_mr},
        )
    session.flush()
    return RiskNotesBuildResult(maturity=table, credit_totals=credit)


__all__ = ["RiskNotesBuildError", "RiskNotesBuildResult", "build_risk_notes"]
