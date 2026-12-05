"""Q3: comparative columns — RestatementSet + PriorStatementImport (booklet 3.1 §3).

The official presentation has three amount columns. ``prior_restatement`` = the
prior period's own ledger build + a documented RestatementSet delta;
``prior_opening`` = a documented PriorStatementImport (the prior-prior year-end as
re-presented). Both are owner data absent from the ledger; the golden fixtures
carry provenance official_workbook_fixture (TEST/DEMO only). These tests prove the
domain arithmetic, the build wiring, and that the fixtures reproduce the official
BS comparative columns 16/16.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.prior_statement import (
    PriorStatementError,
    parse_prior_statement_import,
)
from aram_backend.domain.restatement import (
    RestatementError,
    RestatementSet,
    parse_restatement_set,
    three_column,
)
from aram_backend.models import AuditEntry
from aram_backend.services.audit import verify_chain
from aram_backend.services.multi_period import build_multi_period
from test_multi_period import _seed_pair

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE_DIR = ROOT / "tests" / "golden" / "fixtures"


def _opening_doc(value=429_540_560, note="10"):
    return {
        "year": 1402,
        "provenance": "official_workbook_fixture",
        "lines": [
            {
                "note": note,
                "statement": "BS",
                "value_mr": value,
                "reason": "opening basis 1402 restated",
                "evidence": "financial_1404.xlsx note 22 R54; BS col 10",
            }
        ],
    }


class TestThreeColumnOpening:
    def test_opening_import_independent_of_prior_build(self):
        # prior build 328,178,322; delta 174,759,884 -> restated 502,938,206;
        # opening import 429,540,560 (a different basis, not the prior build).
        rs = parse_restatement_set(
            {
                "year": 1403,
                "entries": [
                    {
                        "note": "10",
                        "statement": "BS",
                        "amount_mr": 174_759_884,
                        "reason": "r",
                        "evidence": "e",
                    }
                ],
            }
        )
        opening = parse_prior_statement_import(_opening_doc()).column("BS")
        cols = three_column({"10": 673_740_637}, {"10": 328_178_322}, rs, "BS", opening=opening)
        assert cols["10"]["current"] == 673_740_637
        assert cols["10"]["prior_restatement"] == 502_938_206
        assert cols["10"]["prior_opening"] == 429_540_560

    def test_opening_only_note_rests_on_zero_base(self):
        # note 17-2 absent from the prior build but present in the opening import:
        # restated = 0 + delta(0) = 0; opening = 14,069,826.
        rs = RestatementSet(year=1403)
        opening = parse_prior_statement_import(_opening_doc(14_069_826, "17-2")).column("BS")
        cols = three_column({"17-2": 0}, {}, rs, "BS", opening=opening)
        assert cols["17-2"]["prior_restatement"] == 0
        assert cols["17-2"]["prior_opening"] == 14_069_826

    def test_legacy_mode_unchanged(self):
        rs = RestatementSet(year=1403)
        cols = three_column({"10": 5}, {"10": 3}, rs, "BS")
        assert cols["10"]["prior_opening"] == 3
        assert cols["10"]["prior_restatement"] == 3


class TestPriorStatementImport:
    def test_parse_and_column(self):
        imp = parse_prior_statement_import(_opening_doc())
        assert imp.year == 1402
        assert imp.provenance == "official_workbook_fixture"
        assert imp.column("BS") == {"10": 429_540_560}
        assert imp.column("IS") == {}

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda d: d.update(year="1402"),
            lambda d: d["lines"][0].update(statement="XX"),
            lambda d: d["lines"][0].update(value_mr="not-int"),
            lambda d: d["lines"][0].update(reason=""),
            lambda d: d["lines"][0].update(evidence=""),
            lambda d: d["lines"][0].pop("note"),
        ],
    )
    def test_invalid_rejected(self, mutate):
        doc = _opening_doc()
        mutate(doc)
        with pytest.raises(PriorStatementError):
            parse_prior_statement_import(doc)

    def test_restatement_provenance_parsed(self):
        rs = parse_restatement_set(
            {"year": 1403, "provenance": "official_workbook_fixture", "entries": []}
        )
        assert rs.provenance == "official_workbook_fixture"
        assert RestatementSet(year=1403).provenance == "owner_document"

    def test_restatement_bad_statement_rejected(self):
        with pytest.raises(RestatementError):
            parse_restatement_set(
                {
                    "year": 1403,
                    "entries": [
                        {
                            "note": "10",
                            "statement": "XX",
                            "amount_mr": 1,
                            "reason": "r",
                            "evidence": "e",
                        }
                    ],
                }
            )


class TestBuildWithOpening:
    def test_opening_import_wiring_and_audit(self, session):
        current, prior = _seed_pair(session)  # prior build note 10 = 429,540,560
        rs = parse_restatement_set(
            {
                "year": 1403,
                "entries": [
                    {
                        "note": "10",
                        "statement": "BS",
                        "amount_mr": 73_397_646,
                        "reason": "restatement",
                        "evidence": "note 22 R45",
                    }
                ],
            }
        )
        opening = parse_prior_statement_import(_opening_doc(300_000_000))
        result = build_multi_period(
            session,
            current.id,
            prior.id,
            restatement=rs,
            statement_types=("BS",),
            opening_import=opening,
            actor="owner",
        )
        session.commit()
        bs = result.columns["BS"]["10"]
        assert bs["prior_opening"] == 300_000_000  # from the import, not the build
        assert bs["prior_restatement"] == 429_540_560 + 73_397_646  # build + delta
        actions = {a.action for a in session.query(AuditEntry).all()}
        assert "prior_statement_imported" in actions
        assert "restatement_applied" in actions
        assert verify_chain(session)


class TestFixtureIntegrity:
    def test_fixtures_provenance(self):
        rs = json.loads((FIXTURE_DIR / "restatement_1403.json").read_text(encoding="utf-8"))
        op = json.loads((FIXTURE_DIR / "prior_statement_1402.json").read_text(encoding="utf-8"))
        assert rs["provenance"] == "official_workbook_fixture"
        assert op["provenance"] == "official_workbook_fixture"
        assert rs["year"] == 1403 and op["year"] == 1402

    def test_restatement_deltas_reproduce_official_restated(self):
        rs = parse_restatement_set(
            json.loads((FIXTURE_DIR / "restatement_1403.json").read_text(encoding="utf-8"))
        )
        # Verified raw 1403 ledger build (MULTIPERIOD) + delta == official BS col 8.
        raw = {"10": 328_178_322, "11": 192_282, "19-1": 83_215_374, "19-2": 235_828_055}
        official = {"10": 502_938_206, "11": 216_237, "19-1": 83_215_373, "19-2": 466_724_525}
        for note, base in raw.items():
            assert base + rs.delta_for(note, "BS") == official[note]

    def test_opening_import_matches_official_col10(self):
        op = parse_prior_statement_import(
            json.loads((FIXTURE_DIR / "prior_statement_1402.json").read_text(encoding="utf-8"))
        )
        col = op.column("BS")
        assert len(col) == 16
        assert col["10"] == 429_540_560
        assert col["17-2"] == 14_069_826
        assert col["19-2"] == 419_375_071
        assert col["16"] == 20_000_000
