"""Rounding policy «گرد سطری + تخصیص باقی‌مانده» on ALL official pairs (Q0-1).

Booklet 3.1 §1: the official rounding is not a single rule — some cells are
half-up only, some floor/truncation only. The resolution is row half-up rounding
plus an integer residual allocated to display lines so they sum to the printed
total (``domain.money.allocate_remainder``, largest remainder). This module
exercises every structured official MR↔rial cell pair (the committed fixture
``tests/golden/official_rounding_pairs.json``, 1250 pairs across 1402–1404) and
locks the policy classification, then proves the residual-allocation invariant.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from aram_backend.domain.money import allocate_remainder, round_half_up
from test_display_group import _NOTE7_GROUPS

_REPO = Path(__file__).resolve().parents[2]
_FIXTURE = _REPO / "tests" / "golden" / "official_rounding_pairs.json"
_M = Decimal(1_000_000)


@pytest.fixture(scope="module")
def pairs_doc() -> dict:
    return json.loads(_FIXTURE.read_text(encoding="utf-8"))


class TestOfficialPairClassification:
    def test_fixture_provenance_and_policy(self, pairs_doc):
        assert pairs_doc["provenance"] == "official_workbook_rounding_pairs"
        assert pairs_doc["policy"] == "row_round_half_up_plus_residual_allocation"
        assert len(pairs_doc["pairs"]) == 1250

    def test_every_pair_matches_its_class(self, pairs_doc):
        for p in pairs_doc["pairs"]:
            hu = int((Decimal(str(p["rial"])) / _M).quantize(Decimal(1), rounding="ROUND_HALF_UP"))
            assert hu == p["half_up"], p
            assert p["mr"] == p["half_up"] + p["delta"], p
            delta = p["delta"]
            expected = "HALF_UP" if delta == 0 else "RESIDUAL" if abs(delta) == 1 else "ANOMALY"
            assert p["policy_class"] == expected, p

    def test_1404_note_pairs_have_zero_anomalies(self, pairs_doc):
        # The acceptance year: every note-sheet MR↔rial pair is half-up or a
        # ±1 residual — the exact row-round + residual-allocation signature.
        note_1404 = [
            p for p in pairs_doc["pairs"] if p["year"] == "1404" and p["sheet_kind"] == "note"
        ]
        assert len(note_1404) == 179
        assert all(abs(p["delta"]) <= 1 for p in note_1404)
        assert all(p["policy_class"] in {"HALF_UP", "RESIDUAL"} for p in note_1404)

    def test_residual_pairs_are_within_one(self, pairs_doc):
        residual = [p for p in pairs_doc["pairs"] if p["policy_class"] == "RESIDUAL"]
        assert residual, "expected residual-allocation pairs"
        assert all(abs(p["delta"]) == 1 for p in residual)

    def test_anomalies_are_documented(self, pairs_doc):
        anomalies = [p for p in pairs_doc["pairs"] if p["policy_class"] == "ANOMALY"]
        assert len(anomalies) == 6
        documented = {
            (a["year"], a["sheet"], a["row"], a["rial_col"], a["mr_col"])
            for a in pairs_doc["anomalies"]
        }
        found = {(p["year"], p["sheet"], p["row"], p["rial_col"], p["mr_col"]) for p in anomalies}
        assert found == documented
        assert all(abs(p["delta"]) >= 2 for p in anomalies)

    def test_summary_counts_lock(self, pairs_doc):
        # Regression lock on the per-year classification counts.
        expected = {
            "1404": {"HALF_UP": 169, "RESIDUAL": 22, "ANOMALY": 1},
            "1403": {"HALF_UP": 272, "RESIDUAL": 14, "ANOMALY": 1},
            "1402": {"HALF_UP": 666, "RESIDUAL": 101, "ANOMALY": 4},
        }
        assert pairs_doc["summary"] == expected


class TestResidualAllocationInvariant:
    def test_allocate_remainder_sums_to_rounded_total(self):
        # Property: for any rial vector and total, the allocated display lines
        # sum exactly to round_half_up(total). This is the policy guarantee that
        # makes printed rows reconcile to the printed total.
        net = [Decimal(g + a) for _, g, a in _NOTE7_GROUPS]
        total = sum(net, Decimal(0))
        lines = allocate_remainder([v / _M for v in net], total / _M, places=0)
        assert sum(lines) == round_half_up(total / _M, 0)

    def test_row_policy_total_needs_no_residual(self):
        # Note 7's official total IS the sum of the per-line half-up rounds
        # (62,814,143), so when the target equals that sum, allocate_remainder
        # returns the half-up lines unchanged (diff == 0).
        net_mr = [round_half_up(Decimal(g + a) / _M, 0) for _, g, a in _NOTE7_GROUPS]
        assert sum(net_mr) == Decimal(62_814_143)
        net = [Decimal(g + a) / _M for _, g, a in _NOTE7_GROUPS]
        lines = allocate_remainder(net, sum(net_mr), places=0)
        assert lines == net_mr

    def test_round_of_sum_differs_from_sum_of_rounds(self):
        # The forensic heart of Q0-1: round-of-sum (62,814,142) != sum-of-rounds
        # (62,814,143). The official uses sum-of-rounds (row unit + grouping).
        net = [Decimal(g + a) for _, g, a in _NOTE7_GROUPS]
        exact_total_mr = sum(net, Decimal(0)) / _M
        assert round_half_up(exact_total_mr, 0) == Decimal(62_814_142)
        assert sum(round_half_up(v / _M, 0) for v in net) == Decimal(62_814_143)

    @pytest.mark.parametrize("seed", range(8))
    def test_allocate_remainder_random_vectors(self, seed):
        import random

        rng = random.Random(seed)
        values = [Decimal(rng.randint(-5_000_000, 5_000_000)) / _M for _ in range(11)]
        total = sum(values, Decimal(0))
        lines = allocate_remainder(values, total, places=0)
        assert sum(lines) == round_half_up(total, 0)
        # Each line stays within 1 MR of its own half-up round (largest remainder).
        for v, ln in zip(values, lines, strict=True):
            assert abs(ln - round_half_up(v, 0)) <= 1
