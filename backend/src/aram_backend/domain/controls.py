"""Blocking financial controls C-01..C-04 (booklet section 7, debt D-02).

Pure, deterministic functions over balance rows and active mappings. Each
returns a :class:`ControlResult` with a Persian message and the affected
accounts/rows. ERROR severity blocks approval (P-09); these are not ignorable
warnings. Sign convention is debit-positive (ADR-013, evidence: 252892/252898
canonical rows satisfy C-01 under debit-positive vs 37% under credit-positive).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

_ZERO = Decimal(0)


@dataclass(frozen=True)
class BalanceRow:
    """One ledger balance row (all amounts exact Decimal rial)."""

    row_number: int
    account_code: str
    opening: Decimal
    debit: Decimal
    credit: Decimal
    closing: Decimal


@dataclass(frozen=True)
class MappingTarget:
    """One active mapping target for an account; weight is a percentage."""

    target: str
    weight: Decimal = Decimal(100)


@dataclass(frozen=True)
class ControlResult:
    code: str
    severity: str
    passed: bool
    message_fa: str
    affected: tuple[str, ...] = field(default_factory=tuple)


def _aggregate(rows: list[BalanceRow]) -> dict[str, dict[str, Decimal]]:
    totals: dict[str, dict[str, Decimal]] = {}
    for row in rows:
        bucket = totals.setdefault(
            row.account_code,
            {"opening": _ZERO, "debit": _ZERO, "credit": _ZERO, "closing": _ZERO},
        )
        bucket["opening"] += row.opening
        bucket["debit"] += row.debit
        bucket["credit"] += row.credit
        bucket["closing"] += row.closing
    return totals


def check_c01(rows: list[BalanceRow]) -> ControlResult:
    """C-01: every row satisfies opening + debit - credit - closing = 0."""
    bad = tuple(
        str(r.row_number)
        for r in rows
        if r.opening + r.debit - r.credit - r.closing != _ZERO
    )
    return ControlResult(
        code="C-01",
        severity="ERROR",
        passed=not bad,
        message_fa=(
            "همهٔ ردیف‌ها: ابتدای دوره + بدهکار − بستانکار − پایان دوره = ۰"
            if not bad
            else f"{len(bad)} ردیف معادلهٔ مانده را نقض می‌کنند"
        ),
        affected=bad,
    )


def check_c02(rows: list[BalanceRow]) -> ControlResult:
    """C-02: trial balance — total debit == total credit and sum(closing) == 0."""
    total_debit = sum((r.debit for r in rows), _ZERO)
    total_credit = sum((r.credit for r in rows), _ZERO)
    total_closing = sum((r.closing for r in rows), _ZERO)
    passed = total_debit == total_credit and total_closing == _ZERO
    return ControlResult(
        code="C-02",
        severity="ERROR",
        passed=passed,
        message_fa=(
            "تراز کل برقرار است: جمع بدهکار = جمع بستانکار و جمع مانده‌ها صفر"
            if passed
            else "تراز کل نقض شده است: جمع بدهکار ≠ جمع بستانکار یا جمع مانده‌ها ≠ صفر"
        ),
        affected=() if passed else ("trial_balance",),
    )


def _is_active(bucket: dict[str, Decimal]) -> bool:
    return any(bucket[k] != _ZERO for k in ("opening", "debit", "credit", "closing"))


def check_c03(
    rows: list[BalanceRow], mappings: dict[str, list[MappingTarget]]
) -> ControlResult:
    """C-03: each active account has exactly one active mapping (or 100% split)."""
    bad: list[str] = []
    for code, bucket in sorted(_aggregate(rows).items()):
        if not _is_active(bucket):
            continue
        targets = mappings.get(code, [])
        if len(targets) == 0:
            bad.append(code)
        elif len(targets) > 1:
            if sum((t.weight for t in targets), _ZERO) != Decimal(100):
                bad.append(code)
    return ControlResult(
        code="C-03",
        severity="ERROR",
        passed=not bad,
        message_fa=(
            "هر حساب فعال دقیقاً یک نگاشت فعال دارد (یا تقسیم ۱۰۰٪)"
            if not bad
            else f"{len(bad)} حساب فعال نگاشت معتبر ندارند"
        ),
        affected=tuple(bad),
    )


def check_c04(
    rows: list[BalanceRow], mappings: dict[str, list[MappingTarget]]
) -> ControlResult:
    """C-04: unmapped active accounts enter the unknown queue and block approval."""
    queue = tuple(
        code
        for code, bucket in sorted(_aggregate(rows).items())
        if _is_active(bucket) and not mappings.get(code)
    )
    return ControlResult(
        code="C-04",
        severity="ERROR",
        passed=not queue,
        message_fa=(
            "صف حساب‌های ناشناخته خالی است"
            if not queue
            else f"{len(queue)} حساب بدون نگاشت در صف ناشناخته؛ تا تعیین تکلیف مانع تأیید"
        ),
        affected=queue,
    )


def run_controls(
    rows: list[BalanceRow], mappings: dict[str, list[MappingTarget]]
) -> list[ControlResult]:
    """Run the Phase-0 blocking control set in stable order."""
    return [check_c01(rows), check_c02(rows), check_c03(rows, mappings), check_c04(rows, mappings)]


__all__ = [
    "BalanceRow",
    "MappingTarget",
    "ControlResult",
    "check_c01",
    "check_c02",
    "check_c03",
    "check_c04",
    "run_controls",
]
