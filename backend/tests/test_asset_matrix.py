"""Q5 part 3: multi-column asset roll-forwards (booklet 3.1 §3).

PPE (note 10-الف, 12 classes) and intangible (note 11, 2 classes) cost +
accumulated-depreciation matrices roll forward per class column. These tests prove
the per-column arithmetic, book value = cost − depreciation, grand totals, identity
validation, the audited service path, and that the golden fixture reproduces the
official closing / book-value / total cells for both years (334/334).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.asset_matrix import (
    AssetBlock,
    AssetColumn,
    parse_column,
    roll_forward_column,
    roll_forward_matrix,
)
from aram_backend.domain.movement import MovementInput
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.asset_matrix_build import build_asset_matrix
from aram_backend.services.audit import verify_chain

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "asset_matrices_1404.json"


def _mv(label, amount):
    return MovementInput(label=label, amount_mr=amount, reason="r", evidence="e")


def _col(key, cost_open, cost_movs, cost_close, dep_open, dep_movs, dep_close):
    return AssetColumn(
        key=key,
        label=key,
        cost=AssetBlock(cost_open, tuple(cost_movs), cost_close),
        dep=AssetBlock(dep_open, tuple(dep_movs), dep_close),
    )


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestAssetColumn:
    def test_single_column_book_value(self):
        col = _col("land", 100, [_mv("add", 50)], 150, 0, [_mv("dep", 20)], 20)
        r = roll_forward_column(col)
        assert r.cost_closing_mr == 150
        assert r.dep_closing_mr == 20
        assert r.book_value_mr == 130
        assert r.cost_identity_ok and r.dep_identity_ok

    def test_identity_failure_detected(self):
        col = _col("x", 100, [_mv("add", 50)], 999, 0, [], 0)
        r = roll_forward_column(col)
        assert not r.cost_identity_ok
        assert r.dep_identity_ok

    def test_zero_movement_column(self):
        col = _col("idle", 0, [], 0, 0, [], 0)
        r = roll_forward_column(col)
        assert r.book_value_mr == 0
        assert r.cost_identity_ok and r.dep_identity_ok


class TestAssetMatrix:
    def test_matrix_totals(self):
        cols = [
            _col("a", 100, [_mv("add", 50)], 150, 10, [_mv("dep", 5)], 15),
            _col("b", 200, [], 200, 20, [_mv("dep", 10)], 30),
        ]
        m = roll_forward_matrix(cols)
        assert m.total_cost_mr == 350
        assert m.total_dep_mr == 45
        assert m.total_book_value_mr == 305
        assert m.all_identity_ok

    def test_matrix_identity_fails_if_any_column_fails(self):
        cols = [
            _col("a", 100, [], 100, 0, [], 0),
            _col("b", 100, [], 999, 0, [], 0),
        ]
        m = roll_forward_matrix(cols)
        assert not m.all_identity_ok


class TestFixtureIntegrity:
    @pytest.fixture()
    def doc(self):
        return json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_all_column_identities(self, doc):
        for group in ("ppe", "intangible"):
            for period in ("current", "prior"):
                cols = [
                    parse_column(
                        {
                            "key": c["key"],
                            "label": c["label"],
                            "cost": c["cost"][period],
                            "dep": c["dep"][period],
                        }
                    )
                    for c in doc[group]["columns"]
                ]
                m = roll_forward_matrix(cols)
                assert m.all_identity_ok, f"{group} {period}"

    def test_ppe_book_values_match_official(self, doc):
        off = doc["ppe"]["official"]
        for period, key in (("current", "book_current"), ("prior", "book_prior")):
            cols = [
                parse_column(
                    {
                        "key": c["key"],
                        "label": c["label"],
                        "cost": c["cost"][period],
                        "dep": c["dep"][period],
                    }
                )
                for c in doc["ppe"]["columns"]
            ]
            m = roll_forward_matrix(cols)
            for r in m.columns:
                assert r.book_value_mr == off[key][r.key], f"{r.key} {period}"

    def test_intangible_book_values_match_official(self, doc):
        off = doc["intangible"]["official"]
        for period, key in (("current", "book_current"), ("prior", "book_prior")):
            cols = [
                parse_column(
                    {
                        "key": c["key"],
                        "label": c["label"],
                        "cost": c["cost"][period],
                        "dep": c["dep"][period],
                    }
                )
                for c in doc["intangible"]["columns"]
            ]
            m = roll_forward_matrix(cols)
            for r in m.columns:
                assert r.book_value_mr == off[key][r.key], f"{r.key} {period}"

    def test_ppe_totals_match_official(self, doc):
        off = doc["ppe"]["official"]
        for period in ("current", "prior"):
            cols = [
                parse_column(
                    {
                        "key": c["key"],
                        "label": c["label"],
                        "cost": c["cost"][period],
                        "dep": c["dep"][period],
                    }
                )
                for c in doc["ppe"]["columns"]
            ]
            m = roll_forward_matrix(cols)
            sfx = "current" if period == "current" else "prior"
            assert m.total_cost_mr == off[f"total_cost_{sfx}"]
            assert m.total_dep_mr == off[f"total_dep_{sfx}"]
            assert m.total_book_value_mr == off[f"total_book_{sfx}"]

    def test_ppe_total_book_matches_bs_note10(self, doc):
        cols = [
            parse_column(
                {
                    "key": c["key"],
                    "label": c["label"],
                    "cost": c["cost"]["current"],
                    "dep": c["dep"]["current"],
                }
            )
            for c in doc["ppe"]["columns"]
        ]
        m = roll_forward_matrix(cols)
        # BS note 10 (PPE) current = 536,767,714
        assert m.total_book_value_mr == 536_767_714

    def test_intangible_total_book_matches_bs_note11(self, doc):
        cols = [
            parse_column(
                {
                    "key": c["key"],
                    "label": c["label"],
                    "cost": c["cost"]["current"],
                    "dep": c["dep"]["current"],
                }
            )
            for c in doc["intangible"]["columns"]
        ]
        m = roll_forward_matrix(cols)
        # BS note 11 (intangible) current = 242,194
        assert m.total_book_value_mr == 242_194


class TestService:
    def test_build_audits_movements(self, session):
        fy = _year(session)
        cols = (_col("land", 100, [_mv("add", 50)], 150, 0, [_mv("dep", 20)], 20),)
        result = build_asset_matrix(session, fy.id, note="10", columns=cols, actor="t")
        assert result.identity_ok
        assert result.matrix.total_book_value_mr == 130
        entries = session.query(AuditEntry).filter_by(action="asset_movement_applied").all()
        assert len(entries) == 2
        assert verify_chain(session)

    def test_build_identity_false_on_bad_closing(self, session):
        fy = _year(session)
        cols = (_col("x", 100, [_mv("add", 50)], 999, 0, [], 0),)
        result = build_asset_matrix(session, fy.id, note="10", columns=cols)
        assert not result.identity_ok
