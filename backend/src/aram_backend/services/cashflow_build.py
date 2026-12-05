"""Cash-flow statement build wiring (booklet 3.1 §3 Q4; indirect method).

Assembles the cash-flow statement from documented activity lines (operating /
investing / financing), the opening cash balance and the FX translation effect,
via the pure-domain contract in ``domain/cashflow.py``. The working-capital
classification and the cash-flow lines are owner presentation data absent from the
ledger; they enter only as documented input (§8 rules 11/13). Each line is recorded
in the hash-chained audit log. The closing-cash identity (net change + FX + opening
= closing) is exposed for the approval gate (C-10). The engine never invents a flow.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from aram_backend.domain.cashflow import CashflowLine, CashflowResult, assemble_cashflow
from aram_backend.services.audit import append_entry


class CashflowBuildError(ValueError):
    """Raised when a cash-flow assembly cannot be performed safely."""


@dataclass(frozen=True)
class CashflowBuildResult:
    """The assembled cash-flow figures + the closing-cash identity verdict."""

    result: CashflowResult
    closing_ok: bool


def build_cashflow(
    session: Session,
    year_id: int,
    *,
    lines: tuple[CashflowLine, ...],
    opening_cash: int,
    fx_effect: int,
    expected_closing: int | None = None,
    actor: str = "",
) -> CashflowBuildResult:
    """Assemble the cash-flow statement and audit every documented line.

    ``expected_closing`` (the official closing cash) enables the C-10 identity
    check; when omitted the closing cash is derived and the check is trivially true.
    No cash flow is fabricated; an empty line list yields opening + FX only.
    """
    result = assemble_cashflow(lines, opening_cash=opening_cash, fx_effect=fx_effect)
    for line in lines:
        append_entry(
            session,
            action="cashflow_line_applied",
            actor=actor,
            year_id=year_id,
            payload={
                "label": line.label,
                "note": line.note,
                "section": line.section,
                "amount_mr": line.amount_mr,
                "reason": line.reason,
                "evidence": line.evidence,
            },
        )
    session.flush()
    closing_ok = expected_closing is None or result.closing_cash == expected_closing
    return CashflowBuildResult(result=result, closing_ok=closing_ok)


__all__ = ["CashflowBuildError", "CashflowBuildResult", "build_cashflow"]
