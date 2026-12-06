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


# Ledger columns a note layout may group by. ``label`` is the printed
# «یادداشت جزء» line; the code levels are the account hierarchy.
_GROUP_COLUMNS = ("label", "detail1", "detail2", "detail3", "detail4")


def _group_rial(
    rows: list[LedgerBalance],
    accounts: set[str],
    sign: int,
    *,
    note: str | None = None,
    group_by: str = "label",
    source_notes: tuple[str, ...] = (),
    split_by_note: bool = False,
) -> dict[str, Decimal]:
    """Sum presentation-sign × statement-basis rial per grouping key.

    When ``split_by_note`` is set the returned mapping is keyed by
    ``f"{source_note}|{key}"`` as well, so a caller can prefer one ledger note's
    figure for a printed cell that several notes feed.


    When ``note`` is given, only rows whose own source note (the ledger's
    «یادداشت کل» column) is that note are counted. One account can feed several
    notes — five receivable accounts carry both long-term loans (12-2) and a
    short-term employee balance (12-1) — so grouping on the detail-note label
    alone would fold one note's balance into the other's «سایر» line. Rows whose
    source note is blank are kept: the column is optional in the source file.

    ``group_by`` selects the key: ``label`` (default, the detail-note line) or a
    code level (``detail1``…``detail4``). A per-counterparty note prints one row
    per *customer account*, which the ledger carries as a code level, not as a
    detail-note label — every such row shares one label.
    """
    if group_by not in _GROUP_COLUMNS:
        raise NoteTableBuildError(f"group_by must be one of {_GROUP_COLUMNS}, got {group_by!r}")
    has_sb = any(b.statement_balance is not None for b in rows)
    groups: dict[str, Decimal] = {}
    for b in rows:
        # The mapped-account filter is an account-level test. A note assembled
        # from several ledger notes (note 27-3 draws on 12-1 and 19-1) keys on a
        # counterparty code that is not a mapped ledger account, so filtering by
        # the mapping set would drop every row it needs. For every other note the
        # filter stands, code-level grouping included.
        if not source_notes and b.account_full_code not in accounts:
            continue
        source_note = (b.source_note or "").strip()
        # A printed note may be assembled from several ledger note codes: note
        # 27-3 (related-party balances) draws its receivable side from ledger
        # note 12-1 and its payable side from 19-1, because the party dimension
        # lives on those notes rather than on a note of its own.
        allowed = source_notes if source_notes else ((note.strip(),) if note else ())
        if allowed and source_note and source_note not in allowed:
            continue
        figure = (b.statement_balance or _ZERO) if has_sb else b.closing
        if group_by == "label":
            key = normalize_fa(b.source_detail_note or "").strip()
            if not key:
                key = normalize_fa(b.account_name or "").strip()
        else:
            key = normalize_fa(getattr(b, f"{group_by}_code", "") or "").strip()
        if not key:
            continue
        groups[key] = groups.get(key, _ZERO) + sign * figure
        if split_by_note and source_note:
            tagged = f"{source_note}|{key}"
            groups[tagged] = groups.get(tagged, _ZERO) + sign * figure
    return groups


def _allocate(values: list[Decimal], policy: str) -> list[Decimal]:
    """Round million-rial lines so they sum to the rounded total (Q0-1 policy).

    ``largest_remainder`` (default) and ``largest_line`` both force the printed
    lines to sum to the rounded note total, distributing the integer residual
    (ADR-045). ``per_line`` rounds every line on its own and lets the printed
    lines sum to whatever they sum to: some official notes are evidently filled
    from a worksheet that rounds each cell independently (note 18-1 rounds
    58,654,446.996 up to 58,654,447 and 1,027,747.255 down to 1,027,747, which no
    residual-preserving policy can reproduce). Choosing it is pack data per note,
    never a fallback: a note keeps the mandated residual policy unless its own
    layout says the official column was filled cell by cell.
    """
    if policy == "per_line":
        return [round_half_up(v) for v in values]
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


def _squeeze(label: str) -> str:
    """Collapse whitespace runs (including the ZWNJ) to one ASCII space.

    The official workbook and the ledger both separate words inconsistently —
    e.g. the ledger prints «اشخاص وابسته-  شركت ملي گاز ايران» with a double
    space where the official note prints a single one, and either side may use
    the Persian half-space (U+200C) for the same word break. ``normalize_fa``
    keeps those characters (they are linguistically meaningful), so label
    equality for *row resolution* needs a whitespace-insensitive view.
    """
    return " ".join(normalize_fa(label).replace("\u200c", " ").split())


def _leaf_name(leaf: dict[str, Any]) -> str:
    """Human identifier of a declared leaf, for unmatched reporting."""
    if "codes" in leaf:
        return str(leaf.get("label") or ",".join(str(c) for c in leaf["codes"]))
    if "code" in leaf:
        return str(leaf["code"])
    return str(leaf.get("label", ""))


def _match_leaf(groups: dict[str, Decimal], leaf: dict[str, Any]) -> str | None:
    """Resolve a declared leaf row to its group.

    A leaf names either a ``label`` (the printed «یادداشت جزء» line, matched
    tolerantly) or an explicit ``code`` (a group_by code level, matched exactly).
    Declaring ``code`` is how a per-counterparty note pins each printed row to a
    customer account without guessing from a repeated label.
    """
    if "code" in leaf:
        code = normalize_fa(str(leaf["code"])).strip()
        return code if code in groups else None
    return _match_group(groups, str(leaf.get("label", "")))


def _leaf_value(groups: dict[str, Decimal], leaf: dict[str, Any]) -> tuple[bool, Decimal]:
    """Exact rial a leaf contributes, plus whether every declared key resolved.

    A leaf may declare ``codes`` (a list of group_by keys) instead of one
    ``code``: one printed line can be the sum of several ledger codes — note 6
    prints «پاداش سنوات و هزینه‌های رفاهی» as the sum of the bonus allocation and
    the organisational-administration allocation, which the ledger keeps apart.
    An unknown code contributes nothing and is reported via the returned flag,
    never silently folded into the line.
    """
    if "codes" in leaf:
        keys = [normalize_fa(str(c)).strip() for c in leaf["codes"]]
        found = [k for k in keys if k in groups]
        total = sum((groups[k] for k in found), _ZERO)
        return (len(found) == len(keys)), total
    key = _match_leaf(groups, leaf)
    if key is None:
        return False, _ZERO
    # ``prefer_note``: when several ledger notes feed one printed cell, the
    # workbook shows one of them rather than their sum. Note 27-3 prints a
    # party's receivable balance and only falls back to the payable note when
    # the receivable note carries nothing for that party.
    prefer = leaf.get("prefer_note")
    if prefer:
        tagged = f"{prefer}|{key}"
        if tagged in groups and groups[tagged] != _ZERO:
            return True, groups[tagged]
        others = [
            v
            for k, v in groups.items()
            if k.endswith("|" + key) and not k.startswith(str(prefer) + "|")
        ]
        if others:
            return True, next((v for v in others if v != _ZERO), _ZERO)
    return True, groups[key]


def _leaf_exact_by_row(
    leaves: list[dict[str, Any]], leaf_rial: list[Decimal]
) -> dict[int, Decimal]:
    """Map each declared leaf row to its exact (unrounded) rial figure."""
    return {int(leaf["row"]): rial for leaf, rial in zip(leaves, leaf_rial, strict=True)}


def _match_group(groups: dict[str, Decimal], label: str) -> str | None:
    """Find the detail-note group matching an official row label (normalized)."""
    target = normalize_fa(label).strip()
    if target in groups:
        return target
    # Whitespace-insensitive match: the two sources pad and split words
    # differently. Only accept it when exactly one group squeezes to the target.
    squeezed = _squeeze(target)
    exact = [k for k in groups if _squeeze(k) == squeezed]
    if len(exact) == 1:
        return exact[0]
    # Prefix match: official labels are sometimes truncated vs the ledger label.
    # Prefer the shortest candidate: a row printed as «سایر» must resolve to the
    # group labelled «سایر», not to a longer one such as «سایر مشتریان» that
    # merely shares the prefix (both exist in the same note).
    candidates = [k for k in groups if k.startswith(target) or target.startswith(k)]
    if len(candidates) == 1:
        return candidates[0]
    shortest = [k for k in candidates if len(k) == min(len(c) for c in candidates)]
    if len(shortest) == 1:
        return shortest[0]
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
    group_by = str(layout.get("group_by", "label"))
    source_notes = tuple(str(x).strip() for x in layout.get("source_notes", ()))
    groups = _group_rial(
        rows,
        accounts,
        sign,
        note=note_number,
        group_by=group_by,
        source_notes=source_notes,
        split_by_note=True,
    )

    prior_groups: dict[str, Decimal] = {}
    if prior_year_id is not None:
        p_accounts = _note_accounts(session, prior_year_id, note_number)
        p_rows = _latest_rows(session, prior_year_id)
        prior_groups = _group_rial(
            p_rows,
            p_accounts,
            sign,
            note=note_number,
            group_by=group_by,
            source_notes=source_notes,
        )

    leaves = layout.get("leaves", [])
    current_col = int(layout["current_col"])
    prior_col = int(layout.get("prior_col", -1))

    # Resolve each leaf to its detail-note group; collect exact rial values.
    leaf_keys: list[str | None] = []
    leaf_rial: list[Decimal] = []
    leaf_prior_rial: list[Decimal] = []
    unmatched: list[str] = []
    for leaf in leaves:
        ok, value = _leaf_value(groups, leaf)
        key = _match_leaf(groups, leaf)
        leaf_keys.append(key)
        if not ok:
            unmatched.append(_leaf_name(leaf))
        leaf_rial.append(value)
        if prior_groups:
            _, pvalue = _leaf_value(prior_groups, leaf)
            leaf_prior_rial.append(pvalue)
        else:
            leaf_prior_rial.append(_ZERO)

    # Residual allocation (Q0-1): convert exact rial to million rial, then round
    # the lines so they sum to the rounded note total. ``residual`` selects the
    # policy: "largest_remainder" (default, fair), "largest_line" (the dominant
    # line absorbs the residual, as the official cash note presents bank), or
    # "per_line" (each leaf keeps its own half-up round; see ``_allocate``).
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
        # A leaf may print into a named column set instead of the note's single
        # current column: note 6 splits every row across «دستمزد مستقیم» (col 7)
        # and «سربار» (col 9) plus their total (col 11), so one value lands in
        # several cells of the same row.
        cols = leaf.get("cols")
        if isinstance(cols, dict):
            for cc, role in cols.items():
                col = int(cc)
                if role == "zero":
                    cells[(r, col)] = 0
                elif role == "current":
                    cells[(r, col)] = int(cv)
                elif role == "prior" and prior_col >= 0 and prior_groups:
                    cells[(r, col)] = int(pv)
                elif role in ("positive", "negative"):
                    # Sign-driven placement: a party note prints a receivable in
                    # its «دریافتنی» column and a payable in its «پرداختنی»
                    # column from the same signed ledger balance (note 27-3).
                    matches = cv > 0 if role == "positive" else cv < 0
                    cells[(r, col)] = int(cv) if matches else 0
        elif not isinstance(cols, dict):
            cells[(r, current_col)] = int(cv)
        row_current[r] = int(cv)
        if key is not None:
            leaf_values[key] = int(cv)
        if prior_col >= 0 and prior_groups:
            if not isinstance(cols, dict) or prior_col not in {int(c) for c in cols}:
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
    #
    # Under ``per_line`` the official column was filled cell by cell, so a
    # subtotal is NOT the sum of the printed leaves — it is the half-up round of
    # the subtotal's own exact rial figure (note 18-1 prints 90,386,404 +
    # 3,236,728 + 4,799,247 = 98,422,379 on the lines but 98,422,378 as their
    # subtotal, because the subtotal's raw 98,422,378.231 rounds down). Summing
    # the rounded leaves would print a subtotal the workbook does not show.
    def _raw_of(of_rows: list[int], exact: dict[int, Decimal]) -> Decimal:
        """Exact rial of a derived row, summing the raw figures it declares."""
        return sum((exact.get(x, _ZERO) for x in of_rows), _ZERO)

    row_current_raw = _leaf_exact_by_row(leaves, leaf_rial)
    row_prior_raw = _leaf_exact_by_row(leaves, leaf_prior_rial)
    per_line = residual == "per_line"
    for der in layout.get("derived", []):
        r = int(der["row"])
        of = [int(x) for x in der["of"]]
        if per_line:
            raw = _raw_of(of, row_current_raw)
            dcv = int(round_half_up(raw / _MILLION))
            row_current_raw[r] = raw
        else:
            dcv = sum(row_current.get(x, 0) for x in of)
        cells[(r, current_col)] = dcv
        row_current[r] = dcv
        # Column-wise totals: any other column the declared rows fill gets the
        # sum of those rows in that same column.
        for c in sorted({cc for x in of for (rr, cc) in cells if rr == x}):
            if c == current_col:
                continue
            cells[(r, c)] = sum(cells.get((x, c), 0) for x in of)
        if prior_col >= 0 and prior_groups:
            if per_line:
                praw = _raw_of(of, row_prior_raw)
                dpv = int(round_half_up(praw / _MILLION))
                row_prior_raw[r] = praw
            else:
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
