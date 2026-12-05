"""Note-table build from the ledger (Q1, booklet 3.1 §3; ADR-041/045/046).

A pure-ledger disclosure note prints one line per *detail-note group*: the source
ledger's «یادداشت جزء» column labels each row with the disclosure line it belongs
to. This service groups a note's mapped accounts by that label, computes each
line's exact rial (presentation sign × statement-balance basis, exactly as
``statement_build``), rounds half-up to million rial, and applies the Q0-1
residual-allocation policy so the lines sum to the rounded note total.

The row→cell layout is **pack data** (``tools/golden_note_layouts.json``), never
guesswork: each leaf row declares its official position and the label that matches
a detail-note group; derived rows (subtotals/totals) sum declared leaf rows. The
engine emits ``{(row, col): million_rial}`` cells for the current and prior columns.

Pure compute over persisted LedgerBalance rows — no source-file re-read, no eval.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.money import allocate_remainder, round_half_up
from aram_backend.domain.normalization import normalize_fa
from aram_backend.models import LedgerBalance, MappingRule, NoteDefinition

_MILLION = Decimal(1_000_000)
_ZERO = Decimal(0)


class NoteTableBuildError(ValueError):
    """Raised when a note-table layout cannot be satisfied from the ledger."""


@dataclass(frozen=True)
class NoteTableResult:
    """Built cells keyed by (row, col), plus the unmapped detail-note groups."""

    cells: dict[tuple[int, int], int]
    unmatched_groups: tuple[str, ...]
    leaf_values: dict[str, int]


def _latest_rows(session: Session, year_id: int) -> list[LedgerBalance]:
    from sqlalchemy import func

    version = session.scalar(
        select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
    )
    if version is None:
        return []
    return list(
        session.scalars(
            select(LedgerBalance).where(
                LedgerBalance.year_id == year_id, LedgerBalance.import_version == version
            )
        ).all()
    )


def _note_accounts(session: Session, year_id: int, note_number: str) -> set[str]:
    note = session.scalar(
        select(NoteDefinition).where(
            NoteDefinition.year_id == year_id, NoteDefinition.note_number == note_number
        )
    )
    if note is None:
        return set()
    rules = session.scalars(
        select(MappingRule).where(
            MappingRule.year_id == year_id, MappingRule.target_note_id == note.id
        )
    ).all()
    return {r.account_code for r in rules}


def _group_rial(rows: list[LedgerBalance], accounts: set[str], sign: int) -> dict[str, Decimal]:
    """Sum presentation-sign × statement-basis rial per normalized detail-note."""
    has_sb = any(b.statement_balance is not None for b in rows)
    groups: dict[str, Decimal] = {}
    for b in rows:
        if b.account_full_code not in accounts:
            continue
        figure = (b.statement_balance or _ZERO) if has_sb else b.closing
        label = normalize_fa(b.source_detail_note or "").strip()
        if not label:
            label = normalize_fa(b.account_name or "").strip()
        groups[label] = groups.get(label, _ZERO) + sign * figure
    return groups


def _allocate(values: list[Decimal], policy: str) -> list[Decimal]:
    """Round million-rial lines so they sum to the rounded total (Q0-1 policy)."""
    if policy == "largest_line":
        rounded = [round_half_up(v) for v in values]
        target = round_half_up(sum(values, _ZERO))
        diff = target - sum(rounded, _ZERO)
        if diff != 0 and rounded:
            # The dominant (largest absolute) line absorbs the residual.
            idx = max(range(len(rounded)), key=lambda i: abs(rounded[i]))
            rounded[idx] += diff
        return rounded
    return allocate_remainder(values, sum(values, _ZERO))


def _match_group(groups: dict[str, Decimal], label: str) -> str | None:
    """Find the detail-note group matching an official row label (normalized)."""
    target = normalize_fa(label).strip()
    if target in groups:
        return target
    # Prefix match: official labels are sometimes truncated vs the ledger label.
    candidates = [k for k in groups if k.startswith(target) or target.startswith(k)]
    if len(candidates) == 1:
        return candidates[0]
    return None


def build_note_table(
    session: Session,
    year_id: int,
    note_number: str,
    layout: dict[str, Any],
    *,
    sign: int = 1,
    prior_year_id: int | None = None,
) -> NoteTableResult:
    """Build a note's table cells from the ledger per its pack layout.

    ``layout`` declares ``sheet``, ``current_col``, ``prior_col``, ``leaves``
    (row + label), ``derived`` (row + of-rows), and optional ``mirror_cols``.
    """
    accounts = _note_accounts(session, year_id, note_number)
    rows = _latest_rows(session, year_id)
    groups = _group_rial(rows, accounts, sign)

    prior_groups: dict[str, Decimal] = {}
    if prior_year_id is not None:
        p_accounts = _note_accounts(session, prior_year_id, note_number)
        p_rows = _latest_rows(session, prior_year_id)
        prior_groups = _group_rial(p_rows, p_accounts, sign)

    leaves = layout.get("leaves", [])
    current_col = int(layout["current_col"])
    prior_col = int(layout.get("prior_col", -1))

    # Resolve each leaf to its detail-note group; collect exact rial values.
    leaf_keys: list[str | None] = []
    leaf_rial: list[Decimal] = []
    leaf_prior_rial: list[Decimal] = []
    unmatched: list[str] = []
    for leaf in leaves:
        key = _match_group(groups, leaf["label"])
        leaf_keys.append(key)
        if key is None:
            unmatched.append(leaf["label"])
            leaf_rial.append(_ZERO)
        else:
            leaf_rial.append(groups[key])
        pkey = _match_group(prior_groups, leaf["label"]) if prior_groups else None
        leaf_prior_rial.append(prior_groups[pkey] if pkey is not None else _ZERO)

    # Residual allocation (Q0-1): convert exact rial to million rial, then round
    # the lines so they sum to the rounded note total. ``residual`` selects the
    # policy: "largest_remainder" (default, fair) or "largest_line" (the dominant
    # line absorbs the residual, as the official cash note presents bank).
    residual = layout.get("residual", "largest_remainder")
    leaf_mr = [v / _MILLION for v in leaf_rial]
    cur_mr = _allocate(leaf_mr, residual)
    prior_mr_exact = [v / _MILLION for v in leaf_prior_rial]
    prior_mr = (
        _allocate(prior_mr_exact, residual)
        if prior_groups
        else [round_half_up(v) for v in prior_mr_exact]
    )

    cells: dict[tuple[int, int], int] = {}
    leaf_values: dict[str, int] = {}
    row_current: dict[int, int] = {}
    row_prior: dict[int, int] = {}
    for leaf, key, cv, pv in zip(leaves, leaf_keys, cur_mr, prior_mr, strict=True):
        r = int(leaf["row"])
        cells[(r, current_col)] = int(cv)
        row_current[r] = int(cv)
        if key is not None:
            leaf_values[key] = int(cv)
        if prior_col >= 0 and prior_groups:
            cells[(r, prior_col)] = int(pv)
            row_prior[r] = int(pv)
        # Mirror columns (e.g. note 14 cost col mirrors net; reduction col = 0).
        for col, mode in layout.get("mirror_cols", {}).items():
            c = int(col)
            if mode == "current":
                cells[(r, c)] = int(cv)
            elif mode == "zero":
                cells[(r, c)] = 0
            elif mode == "prior" and prior_groups:
                cells[(r, c)] = int(pv)

    # Derived rows: sum of declared leaf/derived rows (current + prior).
    for der in layout.get("derived", []):
        r = int(der["row"])
        of = [int(x) for x in der["of"]]
        dcv = sum(row_current.get(x, 0) for x in of)
        cells[(r, current_col)] = dcv
        row_current[r] = dcv
        if prior_col >= 0 and prior_groups:
            dpv = sum(row_prior.get(x, 0) for x in of)
            cells[(r, prior_col)] = dpv
            row_prior[r] = dpv
        for col, mode in layout.get("mirror_cols", {}).items():
            c = int(col)
            if mode == "current":
                cells[(r, c)] = dcv
            elif mode == "zero":
                cells[(r, c)] = 0

    return NoteTableResult(cells=cells, unmatched_groups=tuple(unmatched), leaf_values=leaf_values)
