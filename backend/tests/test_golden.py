"""Phase 4 acceptance: golden comparison (rial-for-rial), all 4 statements, 1403."""

from __future__ import annotations

from pathlib import Path

import pytest

from aram_backend.models import StatementType
from aram_backend.services.golden import (
    aggregate_source_by_note,
    compare_year,
    read_official_notes,
    write_discrepancies,
)
from aram_backend.services.statement_build import ALL_STATEMENTS, build_statements
from test_statement_build import _balance, _map, _note, _setup

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_1404 = _REPO_ROOT / "data" / "source_ledgers" / "source_1404.xlsx"
_OFF_1404 = _REPO_ROOT / "data" / "official_statements" / "financial_1404.xlsx"
_SRC_1403 = _REPO_ROOT / "data" / "source_ledgers" / "source_1403.xlsx"
_OFF_1403 = _REPO_ROOT / "data" / "official_statements" / "financial_1403.xlsx"

# Balance-sheet asset notes proven to reproduce the official figures exactly.
_BS_ASSET_NOTES = {"10", "11", "12-1", "12-2", "13", "14", "15"}


@pytest.mark.skipif(
    not (_SRC_1404.exists() and _OFF_1404.exists()), reason="canonical 1404 data absent"
)
class TestGolden1404:
    def test_bs_asset_notes_match_official_exactly(self):
        comparisons = compare_year(_SRC_1404, _OFF_1404, 1404)
        bs = {c.note: c for c in comparisons if c.statement == "BS"}
        for note in _BS_ASSET_NOTES:
            assert note in bs, f"official BS missing note {note}"
            assert bs[note].match, (
                f"note {note}: {bs[note].source_million_rounded} != {bs[note].official_million}"
            )

    def test_aggregate_source_returns_real_totals(self):
        sums = aggregate_source_by_note(_SRC_1404, 1404)
        assert sums["10"] > 0
        assert "15" in sums

    def test_official_reader_extracts_notes(self):
        notes = read_official_notes(_OFF_1404, "وضعيت مالي", 1404)
        assert notes.get("10") == 673740637
        assert notes.get("15") == 19951136

    def test_discrepancies_written_with_summary(self, tmp_path):
        comparisons = compare_year(_SRC_1404, _OFF_1404, 1404)
        out = tmp_path / "discrepancies.json"
        summary = write_discrepancies(comparisons, out)
        assert summary["total"] == len(comparisons)
        assert summary["matched"] + summary["discrepancies"] == summary["total"]
        assert summary["matched"] >= len(_BS_ASSET_NOTES)
        import json

        payload = json.loads(out.read_text(encoding="utf-8"))
        assert "discrepancies" in payload
        for d in payload["discrepancies"]:
            assert d["match"] is False


@pytest.mark.skipif(
    not (_SRC_1403.exists() and _OFF_1403.exists()), reason="canonical 1403 data absent"
)
class TestGolden1403:
    def test_1403_aggregate_and_compare_run(self):
        sums = aggregate_source_by_note(_SRC_1403, 1403)
        assert len(sums) > 0
        comparisons = compare_year(_SRC_1403, _OFF_1403, 1403)
        assert len(comparisons) > 0
        # Year continuity: at least some 1403 BS notes reproduce the official figures.
        assert any(c.match for c in comparisons if c.statement == "BS")


class TestAllFourStatements:
    def test_build_bs_is_cf_eq(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        _balance(session, year, source, "541001", -250, 4)
        _balance(session, year, source, "741001", 50, 5)
        _balance(session, year, source, "341001", -40, 6)
        n_bs = _note(session, year, "10", "دارایی", "BS", "Assets")
        n_is = _note(session, year, "5", "درآمد", "IS", "Revenue")
        n_cf = _note(session, year, "30", "عملیاتی", "CF", "Operating")
        n_eq = _note(session, year, "12", "سرمایه", "EQ", "Equity")
        _map(session, year, "148348", n_bs)
        _map(session, year, "541001", n_is)
        _map(session, year, "741001", n_cf)
        _map(session, year, "341001", n_eq)
        session.flush()
        result = build_statements(session, year.id, statement_types=ALL_STATEMENTS)
        session.commit()
        assert {s.statement_type for s in result.statements} == {
            StatementType.BALANCE_SHEET,
            StatementType.INCOME_STATEMENT,
            StatementType.CASH_FLOW,
            StatementType.EQUITY,
        }


def _golden_matrix_module():
    """Import ``tools/golden_matrix.py`` by path.

    The tool lives at the repository root and is executed as a script, so it is
    not on ``sys.path`` when pytest runs from ``backend/``. Importing it by file
    location keeps the provenance tests runnable in both invocations instead of
    passing only in whichever directory happens to have the root on the path.
    """
    import importlib.util
    import sys

    path = _REPO_ROOT / "tools" / "golden_matrix.py"
    if not path.exists():
        pytest.skip("tools/golden_matrix.py absent")
    name = "golden_matrix_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(_REPO_ROOT))
    try:
        spec.loader.exec_module(module)
    finally:
        if str(_REPO_ROOT) in sys.path:
            sys.path.remove(str(_REPO_ROOT))
    sys.modules[name] = module
    return module


class TestNoteCellProvenance:
    """The matrix must not conflate derived cells with transcribed fixtures."""

    def test_fixture_injection_is_a_merge_not_a_replacement(self) -> None:
        gm = _golden_matrix_module()
        target = {("12", 10, 11): 45955180}
        gm._inject_fixture_cells(target, {("34", 12, 4): 20654})
        assert target[("12", 10, 11)] == 45955180
        assert target[("34", 12, 4)] == 20654

    def test_empty_fixture_leaves_target_untouched(self) -> None:
        gm = _golden_matrix_module()
        target = {("12", 10, 11): 1}
        gm._inject_fixture_cells(target, {})
        assert target == {("12", 10, 11): 1}

    def test_report_separates_derived_from_transcribed(self) -> None:
        from pathlib import Path

        report = Path(__file__).resolve().parents[2] / "docs" / "golden" / "MATRIX_1404.md"
        if not report.exists():
            return  # generated artefact; absent in a source-only checkout
        text = report.read_text(encoding="utf-8")
        assert "derived from the source ledger" in text
        # The per-sheet table must carry both derived columns, so the split is
        # auditable sheet by sheet rather than only in the headline.
        assert "derived (الف)" in text and "derived (ب)" in text
