"""Analytical counterparty probes must not manufacture source or parity."""

import runpy
from pathlib import Path

import pytest

candidates = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "tools/audit_counterparty_notes.py")
)["candidates"]


def test_missing_source_is_not_a_real_zero():
    assert candidates(None) == (None, None, None)
    assert candidates({}) == (None, None, None)
    assert candidates({"account": 0}) == (0, 0, 0)


def test_mirrored_accounts_are_distinct_hypotheses():
    assert candidates({"one": -3_000_000, "mirror": 3_000_000}) == (0, 3, 3)


def test_negative_accounts_are_summed_not_just_minimum():
    assert candidates({"one": -3_000_000, "two": -2_000_000, "three": 8_000_000}) == (-3, 3, 5)


@pytest.mark.parametrize("raw,expected", [(-1_500_000, 2), (1_500_000, -2)])
def test_half_up_is_signed_and_per_candidate(raw, expected):
    assert candidates({"account": raw})[0] == expected
