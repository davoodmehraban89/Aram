"""Exact-money tests (P-02, D-03, OD-03), including Hypothesis property tests."""

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aram_backend.domain.money import (
    Rial,
    allocate_remainder,
    round_half_up,
)

rial = Rial()


class TestRialRoundTrip:
    @given(st.integers(min_value=-(10**18 - 1), max_value=10**18 - 1))
    @settings(max_examples=300)
    def test_exact_roundtrip_up_to_18_digits(self, n):
        value = Decimal(n)
        stored = rial.process_bind_param(value, dialect=None)
        assert isinstance(stored, int)
        assert rial.process_result_value(stored, dialect=None) == value

    def test_none_roundtrip(self):
        assert rial.process_bind_param(None, dialect=None) is None
        assert rial.process_result_value(None, dialect=None) is None

    def test_float_rejected(self):
        with pytest.raises(TypeError):
            rial.process_bind_param(1.5, dialect=None)

    def test_fractional_rial_rejected(self):
        with pytest.raises(ValueError):
            rial.process_bind_param(Decimal("1.5"), dialect=None)

    def test_non_finite_rejected(self):
        with pytest.raises(ValueError):
            rial.process_bind_param(Decimal("NaN"), dialect=None)

    def test_int_and_text_accepted(self):
        assert rial.process_bind_param(100, dialect=None) == 100
        assert rial.process_bind_param("100", dialect=None) == 100

    def test_large_rial_no_silent_rounding(self):
        big = Decimal("10823163409740108")
        assert rial.process_result_value(
            rial.process_bind_param(big, dialect=None), dialect=None
        ) == big


class TestRoundHalfUp:
    def test_half_up(self):
        assert round_half_up(Decimal("2.5")) == Decimal("3")
        assert round_half_up(Decimal("2.4")) == Decimal("2")
        assert round_half_up(Decimal("-2.5")) == Decimal("-3")

    def test_places(self):
        assert round_half_up(Decimal("1.2345"), 2) == Decimal("1.23")
        assert round_half_up(Decimal("1.2355"), 2) == Decimal("1.24")


class TestAllocateRemainder:
    def test_rows_sum_to_rounded_total(self):
        values = [Decimal("0.5"), Decimal("0.5"), Decimal("0.5")]
        total = sum(values)
        result = allocate_remainder(values, total, 0)
        assert sum(result) == round_half_up(total, 0)

    def test_empty(self):
        assert allocate_remainder([], Decimal(0), 0) == []

    @given(
        st.lists(
            st.integers(min_value=-(10**9), max_value=10**9).map(
                lambda x: Decimal(x) / 100
            ),
            min_size=1,
            max_size=25,
        )
    )
    @settings(max_examples=200)
    def test_property_sum_matches_rounded_total(self, values):
        total = sum(values)
        for places in (0, 2):
            result = allocate_remainder(values, total, places)
            assert sum(result) == round_half_up(total, places)
            assert len(result) == len(values)
