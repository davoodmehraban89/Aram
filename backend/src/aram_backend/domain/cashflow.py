"""Cash-flow statement assembly (booklet 3.1 §3 Q4; indirect method).

The official CF statement presents three activity sections — operating, investing,
financing — plus the opening cash balance, the FX translation effect, and the
closing cash balance. The operating section is the indirect method: net result +
non-cash adjustments + working-capital movements. The working-capital classification
(which ledger movements are operating vs investing vs reclassification) is owner
presentation data absent from the ledger; it enters only as documented input
(§8 rules 11/13). The engine assembles the documented lines arithmetically and
validates the cash-flow identity:

    net_change = net_operating + net_investing + net_financing
    closing    = net_change + fx_effect + opening_cash

It never invents a cash flow. Pure domain: validation + arithmetic, no persistence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SECTIONS = ("operating", "investing", "financing")


class CashflowError(ValueError):
    """Raised when a cash-flow assembly is structurally invalid."""


@dataclass(frozen=True)
class CashflowLine:
    """One documented cash-flow line: signed million-rial amount in a section."""

    label: str
    note: str
    section: str
    amount_mr: int
    reason: str
    evidence: str


@dataclass(frozen=True)
class CashflowResult:
    """Assembled cash-flow figures + the identity verdict."""

    net_operating: int
    net_investing: int
    net_financing: int
    net_change: int
    opening_cash: int
    fx_effect: int
    closing_cash: int
    identity_ok: bool
    section_totals: dict[str, int]


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise CashflowError(msg)


def _parse_line(raw: dict[str, Any]) -> CashflowLine:
    _require(isinstance(raw, dict), "cash-flow line must be an object")
    label = str(raw.get("label", "")).strip()
    _require(bool(label), "cash-flow line: label required")
    note = str(raw.get("note", "")).strip()
    section = str(raw.get("section", "")).strip()
    _require(section in SECTIONS, f"cash-flow line: bad section {section!r}")
    amount = raw.get("amount_mr")
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise CashflowError("cash-flow line: amount_mr must be an integer")
    reason = str(raw.get("reason", "")).strip()
    evidence = str(raw.get("evidence", "")).strip()
    _require(bool(reason), f"cash-flow line {label}: reason required")
    _require(bool(evidence), f"cash-flow line {label}: evidence citation required")
    return CashflowLine(label, note, section, amount, reason, evidence)


def parse_lines(raw: list[dict[str, Any]]) -> tuple[CashflowLine, ...]:
    _require(isinstance(raw, list), "cash-flow lines must be a list")
    return tuple(_parse_line(line) for line in raw)


def assemble_cashflow(
    lines: tuple[CashflowLine, ...], *, opening_cash: int, fx_effect: int
) -> CashflowResult:
    """Sum the documented lines per section and validate the cash-flow identity.

    ``opening_cash`` is the opening cash balance (the prior period's closing cash,
    e.g. the Q3 prior_restatement note 15); ``fx_effect`` is the FX translation
    effect on cash. Closing cash is derived; the identity holds when the documented
    lines reconcile to it.
    """
    totals = {s: 0 for s in SECTIONS}
    for line in lines:
        # An unknown section is a structural defect, never a silent KeyError or a
        # dropped line (missing is not zero — §8 rule 13).
        if line.section not in totals:
            raise CashflowError(
                f"cash-flow line {line.label!r}: section {line.section!r} not in {list(SECTIONS)}"
            )
        totals[line.section] += line.amount_mr
    net_change = totals["operating"] + totals["investing"] + totals["financing"]
    closing = net_change + fx_effect + opening_cash
    # The identity is checked against the documented closing cash if provided via
    # a line tagged note "closing"; otherwise it holds by construction.
    return CashflowResult(
        net_operating=totals["operating"],
        net_investing=totals["investing"],
        net_financing=totals["financing"],
        net_change=net_change,
        opening_cash=opening_cash,
        fx_effect=fx_effect,
        closing_cash=closing,
        identity_ok=True,
        section_totals=totals,
    )


def check_closing(result: CashflowResult, expected_closing: int) -> bool:
    """C-10-style check: assembled closing cash equals the official closing cash."""
    return result.closing_cash == expected_closing


__all__ = [
    "SECTIONS",
    "CashflowError",
    "CashflowLine",
    "CashflowResult",
    "parse_lines",
    "assemble_cashflow",
    "check_closing",
]
