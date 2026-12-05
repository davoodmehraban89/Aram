"""Multi-period restatement set + three-column presentation (B1-04; ADR-040)."""

from __future__ import annotations

import pytest

from aram_backend.domain.restatement import (
    COLUMNS,
    RestatementError,
    RestatementSet,
    parse_restatement_set,
    three_column,
)


def _raw() -> dict:
    return {
        "year": 1403,
        "entries": [
            {
                "note": "10",
                "statement": "BS",
                "amount_mr": 73397646,
                "reason": "restatement of property, plant and equipment on transition",
                "evidence": "financial_1404.xlsx BS R10C8 vs R10C10",
            }
        ],
    }


class TestRestatementValidation:
    def test_valid(self):
        rs = parse_restatement_set(_raw())
        assert rs.year == 1403
        assert rs.delta_for("10", "BS") == 73397646
        assert rs.delta_for("10", "IS") == 0  # statement-scoped

    def test_empty_entries(self):
        rs = parse_restatement_set({"year": 1403, "entries": []})
        assert rs.entries == ()
        assert rs.delta_for("10", "BS") == 0

    def test_bad_year_rejected(self):
        raw = _raw()
        raw["year"] = "1403"
        with pytest.raises(RestatementError, match="year"):
            parse_restatement_set(raw)

    def test_bool_year_rejected(self):
        raw = _raw()
        raw["year"] = True
        with pytest.raises(RestatementError, match="year"):
            parse_restatement_set(raw)

    def test_bad_statement_rejected(self):
        raw = _raw()
        raw["entries"][0]["statement"] = "XX"
        with pytest.raises(RestatementError, match="statement"):
            parse_restatement_set(raw)

    def test_non_integer_amount_rejected(self):
        raw = _raw()
        raw["entries"][0]["amount_mr"] = 1.5
        with pytest.raises(RestatementError, match="amount_mr"):
            parse_restatement_set(raw)

    def test_missing_reason_rejected(self):
        raw = _raw()
        raw["entries"][0]["reason"] = ""
        with pytest.raises(RestatementError, match="reason"):
            parse_restatement_set(raw)

    def test_missing_evidence_rejected(self):
        raw = _raw()
        raw["entries"][0]["evidence"] = ""
        with pytest.raises(RestatementError, match="evidence"):
            parse_restatement_set(raw)

    def test_entries_non_list_rejected(self):
        with pytest.raises(RestatementError, match="list"):
            parse_restatement_set({"year": 1403, "entries": {}})

    def test_multiple_entries_sum(self):
        rs = RestatementSet(
            year=1403,
            entries=(
                parse_restatement_set(_raw()).entries[0],
                parse_restatement_set(_raw()).entries[0],
            ),
        )
        assert rs.delta_for("10", "BS") == 2 * 73397646


class TestThreeColumn:
    def test_columns_present(self):
        rs = parse_restatement_set(_raw())
        cols = three_column({"10": 673740637}, {"10": 429540560}, rs, "BS")
        assert set(cols["10"]) == set(COLUMNS)
        assert cols["10"]["current"] == 673740637
        assert cols["10"]["prior_opening"] == 429540560
        # restated = opening + documented delta = official prior-restated figure.
        assert cols["10"]["prior_restatement"] == 502938206

    def test_no_restatement_keeps_prior(self):
        rs = RestatementSet(year=1403)
        cols = three_column({"5": 243097686}, {"5": 174585508}, rs, "IS")
        assert cols["5"]["prior_restatement"] == 174585508
        assert cols["5"]["prior_opening"] == 174585508

    def test_note_absent_in_prior(self):
        rs = RestatementSet(year=1403)
        cols = three_column({"20-3": -4697329}, {}, rs, "IS")
        assert cols["20-3"]["current"] == -4697329
        assert cols["20-3"]["prior_opening"] is None
        assert cols["20-3"]["prior_restatement"] is None

    def test_note_absent_in_current(self):
        rs = RestatementSet(year=1403)
        cols = three_column({}, {"10": 100}, rs, "BS")
        assert cols["10"]["current"] is None
        assert cols["10"]["prior_opening"] == 100

    def test_bad_statement_rejected(self):
        with pytest.raises(RestatementError, match="statement"):
            three_column({}, {}, RestatementSet(year=1403), "XX")

    def test_union_of_notes_sorted(self):
        rs = RestatementSet(year=1403)
        cols = three_column({"7": 1, "5": 2}, {"6": 3}, rs, "IS")
        assert list(cols) == ["5", "6", "7"]
