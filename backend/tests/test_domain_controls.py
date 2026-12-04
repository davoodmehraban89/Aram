"""Positive and negative tests for blocking controls C-01..C-04 (D-02)."""

from decimal import Decimal

from aram_backend.domain.controls import (
    BalanceRow,
    MappingTarget,
    check_c01,
    check_c02,
    check_c03,
    check_c04,
    run_controls,
)


def row(n, code, o, d, c, cl):
    return BalanceRow(n, code, Decimal(o), Decimal(d), Decimal(c), Decimal(cl))


class TestC01:
    def test_pass(self):
        rows = [row(2, "148348", 100, 50, 20, 130)]
        assert check_c01(rows).passed

    def test_fail_detects_row(self):
        rows = [row(2, "148348", 100, 50, 20, 999)]
        result = check_c01(rows)
        assert not result.passed
        assert result.severity == "ERROR"
        assert result.affected == ("2",)


class TestC02:
    def test_pass(self):
        rows = [row(2, "a", 0, 100, 0, 100), row(3, "b", 0, 0, 100, -100)]
        assert check_c02(rows).passed

    def test_fail_unbalanced(self):
        rows = [row(2, "a", 0, 100, 0, 100)]
        assert not check_c02(rows).passed


class TestC03:
    def test_single_mapping_pass(self):
        rows = [row(2, "a", 0, 100, 0, 100)]
        mappings = {"a": [MappingTarget("BS/Assets/04")]}
        assert check_c03(rows, mappings).passed

    def test_no_mapping_fail(self):
        rows = [row(2, "a", 0, 100, 0, 100)]
        result = check_c03(rows, {})
        assert not result.passed
        assert result.affected == ("a",)

    def test_split_100_pass(self):
        rows = [row(2, "a", 0, 100, 0, 100)]
        mappings = {"a": [MappingTarget("x", Decimal(60)), MappingTarget("y", Decimal(40))]}
        assert check_c03(rows, mappings).passed

    def test_split_not_100_fail(self):
        rows = [row(2, "a", 0, 100, 0, 100)]
        mappings = {"a": [MappingTarget("x", Decimal(60)), MappingTarget("y", Decimal(30))]}
        assert not check_c03(rows, mappings).passed

    def test_zero_balance_account_ignored(self):
        rows = [row(2, "a", 0, 0, 0, 0)]
        assert check_c03(rows, {}).passed


class TestC04:
    def test_empty_queue_pass(self):
        rows = [row(2, "a", 0, 100, 0, 100)]
        assert check_c04(rows, {"a": [MappingTarget("x")]}).passed

    def test_unmapped_active_blocks(self):
        rows = [row(2, "a", 0, 100, 0, 100), row(3, "b", 0, 0, 0, 0)]
        result = check_c04(rows, {})
        assert not result.passed
        assert result.affected == ("a",)  # zero-balance b is not queued


class TestRunControls:
    def test_stable_order(self):
        # R2: the full C-01..C-15 set, always in the same order.
        results = run_controls([], {})
        assert [r.code for r in results] == [f"C-{i:02d}" for i in range(1, 16)]
