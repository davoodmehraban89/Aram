"""Presentation surface for analysed statements (booklet 3.1 §3 Q8 part 2 / F1-02).

Q1–Q7 delivered the measurement engines (cash flow, equity roll-forward, asset
matrices, roll-forwards, related-party, risk, disclosure and PPE sub-notes) as
domain rules plus audit-logging services. Until now they were reachable only from
the golden tools: the product statement path persisted **BS/IS** and nothing else
(``RENDERED_STATEMENTS``). This module is the governed bridge that turns those
engines into a *view* a reviewer can open in the UI.

Design rules (unchanged from the rest of the product):

* **Nothing is fabricated.** Every documented input (cash-flow lines, equity
  movements, asset movements, owner sub-note rows) must be supplied by the caller
  and is audited through its own service. Absent input means "not analysed yet",
  modelled explicitly as ``available=False`` — never as a zero.
* **Read-only.** A view never writes statements and never mutates a year; it only
  runs the engines and returns assembled figures plus their identity verdicts.
* **Missing is not zero.** A requested analysis whose inputs are absent is
  reported as unavailable with a reason, and the identity verdicts that cannot be
  evaluated are reported as ``None`` rather than a false ``True``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from aram_backend.domain.cashflow import CashflowError, CashflowLine
from aram_backend.domain.equity_rollforward import EquityMovement
from aram_backend.models import FiscalYear
from aram_backend.services.cashflow_build import build_cashflow
from aram_backend.services.equity_build import build_equity_rollforward

ANALYSIS_KEYS = ("cashflow", "equity")


class AnalysisViewError(ValueError):
    """Raised when an analysis view cannot be assembled safely."""


@dataclass(frozen=True)
class AnalysisView:
    """One analysed statement: assembled figures or an explicit unavailability."""

    key: str
    available: bool
    reason: str = ""
    identity_ok: bool | None = None
    payload: dict[str, Any] = field(default_factory=dict)


def _cashflow_view(
    session: Session,
    year_id: int,
    *,
    lines: tuple[CashflowLine, ...] | None,
    opening_cash: int | None,
    fx_effect: int,
    expected_closing: int | None,
    actor: str,
) -> AnalysisView:
    if lines is None or opening_cash is None:
        return AnalysisView(
            key="cashflow",
            available=False,
            reason="cash-flow lines and opening cash are documented inputs; none supplied",
        )
    try:
        built = build_cashflow(
            session,
            year_id,
            lines=lines,
            opening_cash=opening_cash,
            fx_effect=fx_effect,
            expected_closing=expected_closing,
            actor=actor,
        )
    except CashflowError as exc:
        raise AnalysisViewError(f"cash flow: {exc}") from exc
    result = built.result
    return AnalysisView(
        key="cashflow",
        available=True,
        identity_ok=built.closing_ok,
        payload={
            "net_operating": result.net_operating,
            "net_investing": result.net_investing,
            "net_financing": result.net_financing,
            "net_change": result.net_change,
            "opening_cash": result.opening_cash,
            "fx_effect": result.fx_effect,
            "closing_cash": result.closing_cash,
            "section_totals": dict(result.section_totals),
            "lines": [
                {
                    "label": line.label,
                    "note": line.note,
                    "section": line.section,
                    "amount_mr": line.amount_mr,
                }
                for line in lines
            ],
        },
    )


def _equity_view(
    session: Session,
    year_id: int,
    *,
    opening: dict[str, int] | None,
    movements: tuple[EquityMovement, ...] | None,
    actor: str,
) -> AnalysisView:
    if opening is None:
        return AnalysisView(
            key="equity",
            available=False,
            reason="equity opening balances are documented inputs; none supplied",
        )
    built = build_equity_rollforward(
        session,
        year_id,
        opening=opening,
        movements=movements or (),
        actor=actor,
    )
    return AnalysisView(
        key="equity",
        available=True,
        identity_ok=built.identity_ok,
        payload={
            "opening": dict(opening),
            "movements": [
                {"label": mv.label, "deltas": dict(mv.deltas), "total": mv.total()}
                for mv in (movements or ())
            ],
            "rows": [
                {"label": row.label, "balances": dict(row.balances), "total": row.total}
                for row in built.rows
            ],
        },
    )


def build_analysis_views(
    session: Session,
    year_id: int,
    *,
    keys: tuple[str, ...] = ANALYSIS_KEYS,
    cashflow_lines: tuple[CashflowLine, ...] | None = None,
    opening_cash: int | None = None,
    fx_effect: int = 0,
    expected_closing: int | None = None,
    equity_opening: dict[str, int] | None = None,
    equity_movements: tuple[EquityMovement, ...] | None = None,
    actor: str = "",
) -> tuple[AnalysisView, ...]:
    """Assemble the requested analysed-statement views for a fiscal year.

    Pure read + audit; no statement is written. Unknown keys are a caller error
    (never silently ignored), consistent with the product's fail-loud posture.
    """
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise AnalysisViewError(f"fiscal year {year_id} does not exist")
    unknown = [k for k in keys if k not in ANALYSIS_KEYS]
    if unknown:
        raise AnalysisViewError(f"unknown analysis keys {unknown}; expected {list(ANALYSIS_KEYS)}")

    views: list[AnalysisView] = []
    for key in keys:
        if key == "cashflow":
            views.append(
                _cashflow_view(
                    session,
                    year_id,
                    lines=cashflow_lines,
                    opening_cash=opening_cash,
                    fx_effect=fx_effect,
                    expected_closing=expected_closing,
                    actor=actor,
                )
            )
        elif key == "equity":
            views.append(
                _equity_view(
                    session,
                    year_id,
                    opening=equity_opening,
                    movements=equity_movements,
                    actor=actor,
                )
            )
    return tuple(views)


__all__ = [
    "ANALYSIS_KEYS",
    "AnalysisView",
    "AnalysisViewError",
    "build_analysis_views",
]
