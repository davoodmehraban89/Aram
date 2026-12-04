"""D-02 + R2 acceptance: the full C-01..C-15 set runs as an ingestion preflight."""

from __future__ import annotations

from decimal import Decimal

from aram_backend.domain.controls import MappingTarget
from aram_backend.ledger_parser import LedgerRecord
from aram_backend.services.preflight import run_preflight


def _rec(row, code, opening, debit, credit, closing, general="14"):
    return LedgerRecord(
        row_number=row,
        account_code=code,
        general_code=general,
        account_name="نمونه",
        source_year=1404,
        entry_type="O",
        t1_code=None,
        t2_code=None,
        t3_code=None,
        t4_code=None,
        opening=Decimal(opening),
        debit=Decimal(debit),
        credit=Decimal(credit),
        closing=Decimal(closing),
    )


def test_clean_ledger_passes_c01_c02():
    # Two accounts that balance: debit total == credit total, closing sums to 0.
    records = [
        _rec(3, "8348", 0, 100, 0, 100),
        _rec(4, "8349", 0, 0, 100, -100),
    ]
    report = run_preflight(records)
    by_code = {r.code: r for r in report.results}
    assert by_code["C-01"].passed
    assert by_code["C-02"].passed


def test_c01_violation_blocks():
    records = [_rec(3, "8348", 0, 100, 0, 999)]  # closing wrong
    report = run_preflight(records)
    assert not report.can_approve
    assert any(r.code == "C-01" and not r.passed for r in report.blocking)


def test_unmapped_accounts_enter_unknown_queue():
    records = [_rec(3, "8348", 0, 100, 0, 100)]
    report = run_preflight(records)  # no mappings
    assert report.unknown_accounts == ("148348",)
    assert not report.can_approve  # C-03/C-04 block approval


def test_mapping_clears_unknown_queue():
    records = [_rec(3, "8348", 0, 100, 0, 100)]
    mappings = {"148348": [MappingTarget(target="note-1")]}
    report = run_preflight(records, mappings=mappings)
    assert report.unknown_accounts == ()
    by_code = {r.code: r for r in report.results}
    assert by_code["C-03"].passed
    assert by_code["C-04"].passed


def test_all_fifteen_controls_present():
    report = run_preflight([_rec(3, "8348", 0, 0, 0, 0)])
    assert [r.code for r in report.results] == [f"C-{i:02d}" for i in range(1, 16)]


def test_contextless_preflight_cannot_claim_approvable():
    # R2: without stored context C-05..C-12 report «اجرا نشد» and block.
    report = run_preflight([_rec(3, "8348", 0, 0, 0, 0)])
    assert not report.can_approve
    unrun = [r for r in report.blocking if not r.ran]
    assert unrun and all(r.message_fa.startswith("اجرا نشد:") for r in unrun)


def test_inactive_account_not_queued():
    # All-zero account is inactive; must not enter the unknown queue.
    report = run_preflight([_rec(3, "8348", 0, 0, 0, 0)])
    assert report.unknown_accounts == ()
