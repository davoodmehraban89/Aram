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
from aram_backend.services.asset_matrix_build import AssetMatrixBuildError, build_asset_matrix
from aram_backend.services.cashflow_build import build_cashflow
from aram_backend.services.disclosure_notes_build import (
    DisclosureNotesBuildError,
    build_disclosure_notes,
)
from aram_backend.services.equity_build import build_equity_rollforward
from aram_backend.services.movement_build import MovementBuildError, build_rollforward
from aram_backend.services.ppe_subnotes_build import PPESubnotesBuildError, build_ppe_subnotes
from aram_backend.services.related_party_build import (
    RelatedPartyBuildError,
    build_related_party_note,
)
from aram_backend.services.risk_notes_build import RiskNotesBuildError, build_risk_notes

# Owner-gated notes: their inputs exist only in the official workbook (classification
# O in docs/analysis/UNDERIVABLE_CELLS.md), so they may be shown from a TEST/DEMO
# fixture but never silently presented as a real-document figure.
OWNER_GATED_KEYS = ("rollforward", "asset_matrix", "related_party", "risk", "disclosure", "ppe")
ANALYSIS_KEYS = ("cashflow", "equity", *OWNER_GATED_KEYS)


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


@dataclass(frozen=True)
class OwnerGatedInputs:
    """Documented inputs for the owner-gated notes, with mandatory provenance.

    These notes cannot be derived from the ledger (see UNDERIVABLE_CELLS.md), so the
    only governed way to display them in a non-production window is an explicitly
    labelled fixture. ``provenance`` must be ``demo``/``official_workbook_fixture``;
    a production provenance is refused here — the real path is owner approval via a
    manual input (ADR-043), not a fixture.
    """

    provenance: str
    rollforward: dict[str, Any] | None = None
    asset_matrix: dict[str, Any] | None = None
    related_party: dict[str, Any] | None = None
    risk: dict[str, Any] | None = None
    disclosure: dict[str, Any] | None = None
    ppe: dict[str, Any] | None = None


_DEMO_PROVENANCE = frozenset({"demo", "official_workbook_fixture"})


def _unavailable(key: str) -> AnalysisView:
    return AnalysisView(
        key=key,
        available=False,
        reason="owner-gated note: documented inputs absent (official workbook only)",
    )


def _owner_gated_view(
    session: Session, year_id: int, key: str, inputs: OwnerGatedInputs | None, actor: str
) -> AnalysisView:
    if inputs is None:
        return _unavailable(key)
    if inputs.provenance not in _DEMO_PROVENANCE:
        raise AnalysisViewError(
            f"{key}: provenance {inputs.provenance!r} is not a demo fixture; owner approval "
            "is required (ADR-043), never a fixture"
        )
    if key not in OWNER_GATED_KEYS:
        raise AnalysisViewError(f"unknown owner-gated key {key!r}")
    data = getattr(inputs, key)
    if data is None:
        return _unavailable(key)
    try:
        if key == "rollforward":
            rf_built = build_rollforward(
                session,
                year_id,
                note=str(data["note"]),
                opening_mr=int(data["opening_mr"]),
                movements=tuple(data["movements"]),
                expected_closing=data.get("expected_closing"),
                actor=actor,
            )
            return AnalysisView(
                key=key,
                available=True,
                identity_ok=rf_built.identity_ok,
                payload={
                    "note": data["note"],
                    "opening_mr": data["opening_mr"],
                    "closing_mr": rf_built.closing_mr,
                    "rows": [
                        {"label": row.label, "balance_mr": row.balance_mr} for row in rf_built.rows
                    ],
                    "provenance": inputs.provenance,
                },
            )
        if key == "asset_matrix":
            am_built = build_asset_matrix(
                session,
                year_id,
                note=str(data["note"]),
                columns=tuple(data["columns"]),
                actor=actor,
            )
            return AnalysisView(
                key=key,
                available=True,
                identity_ok=am_built.identity_ok,
                payload={
                    "note": data["note"],
                    "total_cost_mr": am_built.matrix.total_cost_mr,
                    "total_dep_mr": am_built.matrix.total_dep_mr,
                    "total_book_value_mr": am_built.matrix.total_book_value_mr,
                    "provenance": inputs.provenance,
                },
            )
        if key == "related_party":
            rp_built = build_related_party_note(
                session,
                year_id,
                balances=tuple(data.get("balances", ())),
                transactions=tuple(data.get("transactions", ())),
                actor=actor,
            )
            return AnalysisView(
                key=key,
                available=True,
                identity_ok=None,
                payload={
                    "receivable_mr": rp_built.balance_totals.total_receivable_mr,
                    "payable_mr": rp_built.balance_totals.total_payable_mr,
                    "transferred_assets_mr": rp_built.transaction_totals.total_transferred_assets_mr,
                    "services_mr": rp_built.transaction_totals.total_services_mr,
                    "provenance": inputs.provenance,
                },
            )
        if key == "risk":
            rn_built = build_risk_notes(
                session,
                year_id,
                maturity_rows=tuple(data.get("maturity_rows", ())),
                credit_rows=tuple(data.get("credit_rows", ())),
                actor=actor,
            )
            return AnalysisView(
                key=key,
                available=True,
                identity_ok=None,
                payload={
                    "liquidity_total_mr": rn_built.maturity.grand_total_mr,
                    "credit_total_mr": rn_built.credit_totals.total_mr,
                    "provenance": inputs.provenance,
                },
            )
        if key == "disclosure":
            dn_built = build_disclosure_notes(
                session,
                year_id,
                headcount_rows=tuple(data.get("headcount_rows", ())),
                tax_rows=tuple(data.get("tax_rows", ())),
                actor=actor,
            )
            return AnalysisView(
                key=key,
                available=True,
                identity_ok=None,
                payload={
                    "headcount_total_current": dn_built.headcount.total_current,
                    "headcount_total_prior": dn_built.headcount.total_prior,
                    "tax_grand_total_mr": dn_built.tax_disputes.grand_total_mr,
                    "provenance": inputs.provenance,
                },
            )
        if key == "ppe":
            ps_built = build_ppe_subnotes(
                session,
                year_id,
                regions=tuple(data.get("regions", ())),
                transit_current=int(data.get("transit_current", 0)),
                transit_prior=int(data.get("transit_prior", 0)),
                ownership_rows=tuple(data.get("ownership_rows", ())),
                actor=actor,
            )
            return AnalysisView(
                key=key,
                available=True,
                identity_ok=None,
                payload={
                    "warehouse_total_current_mr": ps_built.warehouse.total_current,
                    "warehouse_total_prior_mr": ps_built.warehouse.total_prior,
                    "ownership_current_mr": ps_built.ownership_current,
                    "ownership_prior_mr": ps_built.ownership_prior,
                    "provenance": inputs.provenance,
                },
            )
    except (
        MovementBuildError,
        AssetMatrixBuildError,
        RelatedPartyBuildError,
        RiskNotesBuildError,
        DisclosureNotesBuildError,
        PPESubnotesBuildError,
    ) as exc:
        raise AnalysisViewError(f"{key}: {exc}") from exc
    raise AnalysisViewError(f"unknown owner-gated key {key!r}")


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
    owner_gated: OwnerGatedInputs | None = None,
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
        elif key in OWNER_GATED_KEYS:
            views.append(_owner_gated_view(session, year_id, key, owner_gated, actor))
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
    "OWNER_GATED_KEYS",
    "OwnerGatedInputs",
    "AnalysisView",
    "AnalysisViewError",
    "build_analysis_views",
]
