"""Ingestion preflight: the full C-01..C-15 set (D-02 + R2, booklet §7).

The controls are evaluated against the parsed ledger rows and the active mapping
rules *before* a fiscal year can be approved. ERROR results block approval
(P-09); they are surfaced, never silently dropped. At ingestion time no mappings
exist yet, so C-03/C-04 report the unknown-account queue — exactly the accounts
that must be mapped in Phase 2 before approval. C-05..C-15 need stored context;
without it they report «اجرا نشد» and block, so this report can never claim a
year is approvable on a partial control set (R2).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.controls import (
    BalanceRow,
    ControlContext,
    ControlResult,
    MappingTarget,
    run_controls,
)
from aram_backend.domain.hierarchy import AccountLevels, canonical_full_code
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.models import MappingRule


@dataclass(frozen=True)
class PreflightReport:
    results: tuple[ControlResult, ...]

    @property
    def blocking(self) -> tuple[ControlResult, ...]:
        return tuple(r for r in self.results if r.severity == "ERROR" and not r.passed)

    @property
    def can_approve(self) -> bool:
        return not self.blocking

    @property
    def unknown_accounts(self) -> tuple[str, ...]:
        for r in self.results:
            if r.code == "C-04":
                return r.affected
        return ()


def _to_balance_rows(records: Iterable[LedgerRecord]) -> list[BalanceRow]:
    rows: list[BalanceRow] = []
    for rec in records:
        code = canonical_full_code(
            AccountLevels(general_code=rec.general_code or "", subsidiary_code=rec.account_code)
        )
        rows.append(
            BalanceRow(
                row_number=rec.row_number,
                account_code=code,
                opening=rec.opening,
                debit=rec.debit,
                credit=rec.credit,
                closing=rec.closing,
            )
        )
    return rows


def _active_mappings(session: Session, year_id: int) -> dict[str, list[MappingTarget]]:
    rules = session.scalars(select(MappingRule).where(MappingRule.year_id == year_id)).all()
    mappings: dict[str, list[MappingTarget]] = {}
    for rule in rules:
        mappings.setdefault(rule.account_code, []).append(
            MappingTarget(target=str(rule.target_note_id), weight=Decimal(100))
        )
    return mappings


def run_preflight(
    records: Iterable[LedgerRecord],
    *,
    session: Session | None = None,
    year_id: int | None = None,
    mappings: dict[str, list[MappingTarget]] | None = None,
    context: ControlContext | None = None,
) -> PreflightReport:
    """Evaluate C-01..C-15 over parsed records.

    ``mappings`` may be supplied directly (pure/test path) or loaded from the
    year's active MappingRule rows when ``session`` and ``year_id`` are given.
    """
    rows = _to_balance_rows(records)
    if mappings is None:
        mappings = (
            _active_mappings(session, year_id)
            if session is not None and year_id is not None
            else {}
        )
    return PreflightReport(results=tuple(run_controls(rows, mappings, context)))


__all__ = ["PreflightReport", "run_preflight"]
