"""Blocking financial controls C-01..C-15 (booklet 1 section 7; R2 of booklet 2.1).

Pure, deterministic functions over balance rows and active mappings. Each
returns a :class:`ControlResult` with a Persian message and the affected
accounts/rows. ERROR severity blocks approval (P-09); these are not ignorable
warnings. Sign convention is debit-positive (ADR-013, evidence: 252892/252898
canonical rows satisfy C-01 under debit-positive vs 37% under credit-positive).

R2 rule (booklet 2.1): a control whose inputs are unavailable reports
"اجرا نشد: <دلیل>" and **blocks approval** — an unrun ERROR control is never
treated as a pass. Optional inputs travel in :class:`ControlContext`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

_ZERO = Decimal(0)


@dataclass(frozen=True)
class BalanceRow:
    """One ledger balance row (all amounts exact Decimal rial).

    ``statement_balance`` is the reclassified figure some source rows carry
    instead of CLOSING. Like CLOSING it is debit-positive, so the section display
    sign applies to it too (ADR-032, measured: BS 16/16 against the official
    1404 balance sheet). C-01/C-02 still audit the raw debit/credit columns.
    """

    row_number: int
    account_code: str
    opening: Decimal
    debit: Decimal
    credit: Decimal
    closing: Decimal
    statement_balance: Decimal | None = None
    source_note: str = ""

    def display(self, sign: Decimal, basis: str = "auto") -> Decimal:
        """The figure a statement line shows for this row under ``sign``.

        Mirrors ``build_statements`` exactly (ADR-032). ``basis`` is decided by
        the import, not guessed per row: when a source provides statement
        balances at all, that column is the statement figure and a row without
        one contributes nothing (falling back to CLOSING there contaminated the
        official comparison); otherwise CLOSING is the figure.
        """
        if basis == "statement_balance":
            figure = self.statement_balance if self.statement_balance is not None else _ZERO
        elif basis == "closing":
            figure = self.closing
        else:
            figure = self.statement_balance if self.statement_balance is not None else self.closing
        return figure * sign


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
    ran: bool = True


@dataclass(frozen=True)
class EquityMovement:
    """One equity row: opening + changes must equal closing (C-09)."""

    label: str
    opening: Decimal
    changes: Decimal
    closing: Decimal


@dataclass(frozen=True)
class OfficialComparison:
    """One (statement, note) comparison against the official statements (C-13)."""

    key: str
    ours: Decimal
    official: Decimal


@dataclass(frozen=True)
class ControlContext:
    """Optional inputs for C-05..C-15. ``None`` means "not available".

    Every unavailable input makes its control report «اجرا نشد» and block
    approval, so a year can never be approved on an incomplete control set.
    """

    prior_closing: dict[str, Decimal] | None = None
    bs_sections: dict[str, Decimal] | None = None
    note_totals: dict[str, Decimal] | None = None
    line_totals: dict[str, Decimal] | None = None
    is_net_profit: Decimal | None = None
    eq_retained_change: Decimal | None = None
    explicit_adjustments: Decimal = _ZERO
    eq_movements: tuple[EquityMovement, ...] | None = None
    cf_net_change: Decimal | None = None
    cash_opening: Decimal | None = None
    cash_closing: Decimal | None = None
    known_codes: frozenset[str] | None = None
    natures: dict[str, str] | None = None
    note_ids: frozenset[str] | None = None
    official: tuple[OfficialComparison, ...] | None = None
    mode: str = "ui"  # "ci" makes C-13 ERROR; "ui" makes it INFO (booklet 1 §7)
    change_threshold_pct: Decimal = Decimal(50)
    basis: str = "auto"  # statement figure basis of the import (ADR-032)


def _not_run(code: str, severity: str, reason: str) -> ControlResult:
    """An unrun control never passes: it blocks and says why (booklet 2.1 R2)."""
    return ControlResult(
        code=code, severity=severity, passed=False, message_fa=f"اجرا نشد: {reason}", ran=False
    )


def _result(code: str, severity: str, bad: tuple[str, ...], ok: str, fail: str) -> ControlResult:
    return ControlResult(
        code=code,
        severity=severity,
        passed=not bad,
        message_fa=ok if not bad else fail,
        affected=bad,
    )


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
        str(r.row_number) for r in rows if r.opening + r.debit - r.credit - r.closing != _ZERO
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


def check_c03(rows: list[BalanceRow], mappings: dict[str, list[MappingTarget]]) -> ControlResult:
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


def check_c04(rows: list[BalanceRow], mappings: dict[str, list[MappingTarget]]) -> ControlResult:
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


def check_c05(rows: list[BalanceRow], prior_closing: dict[str, Decimal] | None) -> ControlResult:
    """C-05: prior-year closing == current-year opening, account by account."""
    if prior_closing is None:
        return _not_run("C-05", "ERROR", "مانده پایان سال مالی قبل در دسترس نیست")
    opening = {code: b["opening"] for code, b in _aggregate(rows).items()}
    bad = tuple(
        code
        for code in sorted(set(opening) | set(prior_closing))
        if opening.get(code, _ZERO) != prior_closing.get(code, _ZERO)
    )
    return _result(
        "C-05",
        "ERROR",
        bad,
        "مانده پایان سال قبل با مانده ابتدای سال جاری برای همهٔ حساب‌ها برابر است",
        f"{len(bad)} حساب مانده ابتدای سالشان با پایان سال قبل نمی‌خواند",
    )


def check_c06(bs_sections: dict[str, Decimal] | None) -> ControlResult:
    """C-06: assets == liabilities + equity on the balance sheet."""
    if bs_sections is None:
        return _not_run("C-06", "ERROR", "صورت وضعیت مالی ساخته نشده است")
    missing = [k for k in ("Assets", "Liabilities", "Equity") if k not in bs_sections]
    if missing:
        return _not_run("C-06", "ERROR", f"بخش‌های غایب در ترازنامه: {'، '.join(missing)}")
    assets = bs_sections["Assets"]
    other = bs_sections["Liabilities"] + bs_sections["Equity"]
    return _result(
        "C-06",
        "ERROR",
        () if assets == other else ("balance_sheet",),
        "معادلهٔ ترازنامه برقرار است: دارایی‌ها = بدهی‌ها + حقوق مالکانه",
        "معادلهٔ ترازنامه نقض شده است: دارایی‌ها ≠ بدهی‌ها + حقوق مالکانه",
    )


def check_c07(
    note_totals: dict[str, Decimal] | None, line_totals: dict[str, Decimal] | None
) -> ControlResult:
    """C-07: each note total equals its statement line, keyed by (statement, note)."""
    if note_totals is None or line_totals is None:
        return _not_run("C-07", "ERROR", "جمع یادداشت‌ها یا سطرهای صورت در دسترس نیست")
    bad = tuple(
        key
        for key in sorted(set(note_totals) | set(line_totals))
        if note_totals.get(key, _ZERO) != line_totals.get(key, _ZERO)
    )
    return _result(
        "C-07",
        "ERROR",
        bad,
        "جمع هر یادداشت با سطر متناظر در صورت برابر است",
        f"{len(bad)} یادداشت جمعشان با سطر متناظر صورت نمی‌خواند",
    )


def check_c08(
    is_net_profit: Decimal | None,
    eq_retained_change: Decimal | None,
    explicit_adjustments: Decimal = _ZERO,
) -> ControlResult:
    """C-08: IS net result == change in retained earnings (EQ) + explicit adjustments."""
    if is_net_profit is None or eq_retained_change is None:
        return _not_run("C-08", "ERROR", "سود خالص یا تغییر سود انباشته در دسترس نیست")
    passed = is_net_profit == eq_retained_change + explicit_adjustments
    return _result(
        "C-08",
        "ERROR",
        () if passed else ("retained_earnings",),
        "سود و زیان خالص با تغییر سود انباشته (با اصلاحات صریح) برابر است",
        "سود و زیان خالص با تغییر سود انباشته نمی‌خواند",
    )


def check_c09(eq_movements: tuple[EquityMovement, ...] | None) -> ControlResult:
    """C-09: for every equity row, opening + changes == closing."""
    if eq_movements is None:
        return _not_run("C-09", "ERROR", "صورت تغییرات حقوق مالکانه ساخته نشده است")
    if not eq_movements:
        return _not_run("C-09", "ERROR", "هیچ ردیف حقوق مالکانه‌ای برای بررسی وجود ندارد")
    bad = tuple(m.label for m in eq_movements if m.opening + m.changes != m.closing)
    return _result(
        "C-09",
        "ERROR",
        bad,
        "برای هر ردیف حقوق مالکانه: مانده ابتدا + تغییرات = مانده پایان",
        f"{len(bad)} ردیف حقوق مالکانه معادلهٔ مانده را نقض می‌کنند",
    )


def check_c10(
    cf_net_change: Decimal | None, cash_opening: Decimal | None, cash_closing: Decimal | None
) -> ControlResult:
    """C-10: CF net change in cash == closing cash - opening cash (per BS)."""
    if cf_net_change is None or cash_opening is None or cash_closing is None:
        return _not_run("C-10", "ERROR", "جریان نقدی یا مانده‌های نقد ترازنامه در دسترس نیست")
    passed = cf_net_change == cash_closing - cash_opening
    return _result(
        "C-10",
        "ERROR",
        () if passed else ("cash_flow",),
        "تغییر خالص وجه نقد با تفاضل مانده نقد پایان و ابتدا برابر است",
        "تغییر خالص وجه نقد با تفاضل مانده نقد ترازنامه نمی‌خواند",
    )


def check_c11(rows: list[BalanceRow], known_codes: frozenset[str] | None) -> ControlResult:
    """C-11: every subsidiary has its general parent; children sum to a posted parent.

    Canonical identity is general + subsidiary (ADR-014), so the parent of a
    subsidiary code is its leading general code.
    """
    if known_codes is None:
        return _not_run("C-11", "ERROR", "فهرست کدهای حساب سال در دسترس نیست")
    totals = _aggregate(rows)
    bad: list[str] = []
    children: dict[str, Decimal] = {}
    for code, bucket in sorted(totals.items()):
        if len(code) <= 2:
            continue
        parent = code[:2]
        if parent not in known_codes:
            bad.append(code)
            continue
        children[parent] = children.get(parent, _ZERO) + bucket["closing"]
    for parent, total in sorted(children.items()):
        if parent in totals and totals[parent]["closing"] != total:
            bad.append(parent)
    return _result(
        "C-11",
        "ERROR",
        tuple(bad),
        "سلسله‌مراتب حساب‌ها برقرار است: والد موجود و جمع فرزندان = والد",
        f"{len(bad)} کد سلسله‌مراتب را نقض می‌کنند (والد غایب یا جمع ناسازگار)",
    )


def check_c12(
    mappings: dict[str, list[MappingTarget]], note_ids: frozenset[str] | None
) -> ControlResult:
    """C-12: no note without a mapping, and no mapping to a nonexistent note."""
    if note_ids is None:
        return _not_run("C-12", "ERROR", "فهرست یادداشت‌های سال در دسترس نیست")
    targets = {t.target for targets in mappings.values() for t in targets}
    orphan_notes = tuple(sorted(note_ids - targets))
    dangling = tuple(sorted(targets - note_ids))
    bad = orphan_notes + dangling
    return _result(
        "C-12",
        "ERROR",
        bad,
        "هر یادداشت نگاشت دارد و هیچ نگاشتی به یادداشت ناموجود اشاره نمی‌کند",
        f"{len(orphan_notes)} یادداشت بدون نگاشت و {len(dangling)} نگاشت به یادداشت ناموجود",
    )


def check_c13(official: tuple[OfficialComparison, ...] | None, mode: str = "ui") -> ControlResult:
    """C-13: agreement with the official statements — ERROR in CI, INFO in the UI."""
    severity = "ERROR" if mode == "ci" else "INFO"
    if official is None:
        return _not_run("C-13", severity, "صورت‌های رسمی برای مقایسه در دسترس نیست")
    bad = tuple(c.key for c in official if c.ours != c.official)
    return _result(
        "C-13",
        severity,
        bad,
        "خروجی با صورت‌های رسمی مطابقت دارد",
        f"{len(bad)} قلم با صورت‌های رسمی اختلاف دارد",
    )


def check_c14(
    rows: list[BalanceRow],
    prior_closing: dict[str, Decimal] | None,
    threshold_pct: Decimal = Decimal(50),
) -> ControlResult:
    """C-14 (WARN): movement beyond the threshold relative to the prior year."""
    if prior_closing is None:
        return _not_run("C-14", "WARN", "مانده سال قبل برای تحلیل تغییر در دسترس نیست")
    bad: list[str] = []
    for code, bucket in sorted(_aggregate(rows).items()):
        prior = prior_closing.get(code, _ZERO)
        if prior == _ZERO:
            continue
        change_pct = abs(bucket["closing"] - prior) / abs(prior) * Decimal(100)
        if change_pct > threshold_pct:
            bad.append(code)
    return _result(
        "C-14",
        "WARN",
        tuple(bad),
        "تغییر ناگهانی بیش از آستانه نسبت به سال قبل دیده نشد",
        f"{len(bad)} حساب تغییر بیش از آستانه نسبت به سال قبل دارند (نیازمند توضیح)",
    )


def check_c15(rows: list[BalanceRow], natures: dict[str, str] | None) -> ControlResult:
    """C-15 (WARN): an account carrying a balance contrary to its nature."""
    if natures is None:
        return _not_run("C-15", "WARN", "ماهیت حساب‌ها در دسترس نیست")
    bad: list[str] = []
    for code, bucket in sorted(_aggregate(rows).items()):
        nature = (natures.get(code) or "").strip().lower()
        closing = bucket["closing"]
        if nature in {"debit", "بدهکار"} and closing < _ZERO:
            bad.append(code)
        elif nature in {"credit", "بستانکار"} and closing > _ZERO:
            bad.append(code)
    return _result(
        "C-15",
        "WARN",
        tuple(bad),
        "هیچ حسابی مانده خلاف ماهیت ندارد",
        f"{len(bad)} حساب مانده خلاف ماهیت دارند (نیازمند توضیح)",
    )


def run_controls(
    rows: list[BalanceRow],
    mappings: dict[str, list[MappingTarget]],
    context: ControlContext | None = None,
) -> list[ControlResult]:
    """Run the full C-01..C-15 set in stable order.

    Without a context every context-dependent control reports «اجرا نشد» and
    blocks approval, so an incomplete control set can never approve a year.
    """
    ctx = context or ControlContext()
    return [
        check_c01(rows),
        check_c02(rows),
        check_c03(rows, mappings),
        check_c04(rows, mappings),
        check_c05(rows, ctx.prior_closing),
        check_c06(ctx.bs_sections),
        check_c07(ctx.note_totals, ctx.line_totals),
        check_c08(ctx.is_net_profit, ctx.eq_retained_change, ctx.explicit_adjustments),
        check_c09(ctx.eq_movements),
        check_c10(ctx.cf_net_change, ctx.cash_opening, ctx.cash_closing),
        check_c11(rows, ctx.known_codes),
        check_c12(mappings, ctx.note_ids),
        check_c13(ctx.official, ctx.mode),
        check_c14(rows, ctx.prior_closing, ctx.change_threshold_pct),
        check_c15(rows, ctx.natures),
    ]


__all__ = [
    "BalanceRow",
    "ControlContext",
    "ControlResult",
    "EquityMovement",
    "MappingTarget",
    "OfficialComparison",
    "check_c01",
    "check_c02",
    "check_c03",
    "check_c04",
    "check_c05",
    "check_c06",
    "check_c07",
    "check_c08",
    "check_c09",
    "check_c10",
    "check_c11",
    "check_c12",
    "check_c13",
    "check_c14",
    "check_c15",
    "run_controls",
]
