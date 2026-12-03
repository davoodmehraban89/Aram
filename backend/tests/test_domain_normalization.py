"""Tests for the single-source Persian normalization (P-03, P-04, D-04, D-05)."""

from decimal import Decimal

import pytest

from aram_backend.domain.normalization import (
    NormalizationError,
    decimal_from_cell,
    normalize_code,
    normalize_fa,
)


class TestNormalizeFa:
    def test_arabic_letters_to_persian(self):
        assert normalize_fa("سودوزيان") == "سودوزیان"
        assert normalize_fa("وضعيت مالي") == "وضعیت مالی"
        assert normalize_fa("حقوق مالكانه") == "حقوق مالکانه"

    def test_persian_and_arabic_digits_to_latin(self):
        assert normalize_fa("۱۴۰۴") == "1404"
        assert normalize_fa("١٤٠٤") == "1404"

    def test_removes_nbsp_tatweel_and_controls(self):
        assert normalize_fa("الف\u00a0بـج\x00د") == "الفبجد"

    def test_preserves_zwnj_half_space(self):
        assert normalize_fa("دارایی\u200cها") == "دارایی\u200cها"

    def test_trim(self):
        assert normalize_fa("  سلام  ") == "سلام"

    def test_idempotent(self):
        for sample in ("سودوزيان", "۱۴۰۴", "دارایی\u200cها", "وضعيت مالي"):
            once = normalize_fa(sample)
            assert normalize_fa(once) == once


class TestNormalizeCode:
    def test_text_leading_zeros_preserved(self):
        assert normalize_code("0101", row=2, field="حساب") == "0101"

    def test_persian_digit_code_stays_text(self):
        assert normalize_code("۰۱۰۱", row=2, field="حساب") == "0101"

    def test_integer_code_exact(self):
        assert normalize_code(8348, row=2, field="حساب") == "8348"

    def test_integral_float_code(self):
        assert normalize_code(101.0, row=2, field="حساب") == "101"

    def test_non_integral_float_code_raises(self):
        with pytest.raises(NormalizationError):
            normalize_code(101.5, row=2, field="حساب")

    def test_bool_and_none_raise(self):
        with pytest.raises(NormalizationError):
            normalize_code(True, row=2, field="حساب")
        with pytest.raises(NormalizationError):
            normalize_code(None, row=2, field="حساب")

    def test_empty_text_raises(self):
        with pytest.raises(NormalizationError):
            normalize_code("   ", row=2, field="حساب")


class TestDecimalFromCell:
    def test_float_uses_shortest_roundtrip_repr(self):
        # 0.1 + 0.2 must not become the binary expansion nor lose precision.
        assert decimal_from_cell(0.1 + 0.2, row=2, field="Debit") == Decimal(
            "0.30000000000000004"
        )
        assert decimal_from_cell(0.1, row=2, field="Debit") == Decimal("0.1")

    def test_integer_and_decimal(self):
        assert decimal_from_cell(5, row=2, field="Debit") == Decimal(5)
        assert decimal_from_cell(Decimal("1.25"), row=2, field="Debit") == Decimal("1.25")

    def test_persian_digits_and_separators(self):
        assert decimal_from_cell("۱۲۳٬۴۵۶", row=2, field="Debit") == Decimal(123456)
        assert decimal_from_cell("1,234.5", row=2, field="Debit") == Decimal("1234.5")

    def test_non_numeric_and_non_finite_raise(self):
        with pytest.raises(NormalizationError):
            decimal_from_cell("abc", row=2, field="Debit")
        with pytest.raises(NormalizationError):
            decimal_from_cell(float("nan"), row=2, field="Debit")
        with pytest.raises(NormalizationError):
            decimal_from_cell(None, row=2, field="Debit")
        with pytest.raises(NormalizationError):
            decimal_from_cell(True, row=2, field="Debit")
