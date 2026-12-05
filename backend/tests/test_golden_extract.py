"""Tests for the golden extractor + matrix classification (booklet 3 §6, D1-02/T1-01).

The tools live at repo root (``tools/``), outside the backend package, so they are
loaded by path. These tests prove the invariants the golden matrix relies on:
#REF! is never zero, year columns are first-match-wins, cell addresses are stable,
the golden JSON is tied to the protected source by SHA-256, and the per-cell
status classifier behaves (no tolerance is applied as a pass).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gx():
    return _load("golden_extract", ROOT / "tools" / "golden_extract.py")


@pytest.fixture(scope="module")
def gm():
    return _load("golden_matrix", ROOT / "tools" / "golden_matrix.py")


def test_normalize_label(gx):
    assert gx.normalize_label("دارايي\u200cهاي ثابت") == "دارایی های ثابت"
    assert gx.normalize_label("  شركت   انتقال ") == "شرکت انتقال"
    assert gx.normalize_label(None) == ""


def test_error_and_numeric(gx):
    assert gx.is_error("#REF!") and gx.is_error("#N/A") and gx.is_error("#VALUE!")
    assert not gx.is_error("123") and not gx.is_error(None)
    assert gx.is_numeric(5) and gx.is_numeric(-1.5)
    assert not gx.is_numeric(True) and not gx.is_numeric("5") and not gx.is_numeric(None)


def test_cell_address(gx):
    assert gx.cell_address("سودوزيان", 14, 12) == "سودوزيان!R14C12"


def test_year_columns_first_match_wins(gx):
    # col5 = "سال 1404" (main), col11 = bare 1404 (adjustment) must NOT overwrite.
    rows = [
        ("title", None, None, None, None, "سال 1404", None, "سال 1403", None, None, None, 1404),
        (None, None, None, "یادداشت", None, None, None, None, None, None, None, None),
    ]
    # header row must carry the note caption for anchoring
    rows[1] = (
        None,
        None,
        None,
        "یادداشت",
        None,
        "سال 1404",
        None,
        "سال 1403",
        None,
        None,
        None,
        1404,
    )
    cols = gx._year_columns(rows)
    assert cols[1404] == 5
    assert cols[1403] == 7
    assert 11 not in cols.values()  # adjustment column stays unmapped


def test_ref_error_is_null_not_zero(gx):
    rows = [
        (None, "label", "6", "6", None, "#REF!", None, 100),
    ]
    cells = gx.extract_statement("سودوزيان", rows)
    ref = [c for c in cells if c["ref_error"]]
    assert len(ref) == 1
    assert ref[0]["value"] is None  # never 0
    num = [c for c in cells if not c["ref_error"]]
    assert num[0]["value"] == 100


def test_note_cells_capture_errors(gx):
    rows = [(None, 5, "#REF!", 0, -3)]
    cells = gx.extract_note_cells("13", rows)
    assert sum(1 for c in cells if c["ref_error"]) == 1
    assert sum(1 for c in cells if not c["ref_error"]) == 3  # 5, 0, -3
    assert all(c["cell"].startswith("13!R1C") for c in cells)


@pytest.mark.parametrize(
    "built,official,expected",
    [
        (100, 100, "MATCH"),
        (-100, 100, "SIGN_ONLY"),
        (245897446, 245897444, "ROUND"),
        (431960, 1543514, "VALUE_DIFF"),
        (None, 100, "MISSING_ENGINE"),
        (100, None, "MISSING_OFFICIAL"),
        (None, None, "MISSING_OFFICIAL"),
    ],
)
def test_classify(gm, built, official, expected):
    assert gm.classify(built, official) == expected


def test_classify_round_is_not_pass(gm):
    # ROUND is a classification, never silently treated as MATCH.
    assert gm.classify(245897446, 245897444) == "ROUND"
    assert gm.classify(245897446, 245897444) != "MATCH"


def test_golden_json_tied_to_protected_source():
    for year in (1402, 1403, 1404):
        golden = json.loads(
            (ROOT / "tests" / "golden" / f"official_{year}.json").read_text(encoding="utf-8")
        )
        src = ROOT / "data" / "official_statements" / f"financial_{year}.xlsx"
        assert golden["source_sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()
        assert golden["schema"] == "aram.golden/v1"
        assert golden["year"] == year
        # counts are internally consistent
        numeric = sum(1 for cs in golden["statements"].values() for c in cs if not c["ref_error"])
        numeric += sum(1 for c in golden["note_cells"] if not c["ref_error"])
        assert numeric == golden["counts"]["numeric_cells"]


def test_golden_is_cells_present():
    golden = json.loads(
        (ROOT / "tests" / "golden" / "official_1404.json").read_text(encoding="utf-8")
    )
    is_main = {
        c["internal_note"] or c["printed_note"]: c["value"]
        for c in golden["statements"]["IS"]
        if c["period"] == 1404 and c["col"] == 6
    }
    assert is_main["5"] == 243097686
    assert is_main["6"] == -245897444
    assert is_main["7"] == -62814143
    assert is_main["8"] == 1543514
    assert is_main["9"] == -10601182
    assert is_main["20-3"] == -4697329


# --- Q0-3: matrix redefinition (dual headline + per-note source) ---


def _nc(sheet, col, value, ref_error=False):
    return {"sheet": sheet, "col": col, "value": value, "ref_error": ref_error}


def test_rial_columns_detects_rial_scale(gm):
    cells = [
        _nc("13", 13, 62814143),  # MR (< 1e9)
        _nc("13", 23, 62814141756969),  # rial (>= 1e9)
        _nc("14", 4, 979221),  # MR
        _nc("14", 44, 979221631085),  # rial
        _nc("14", 44, 5),  # same rial column, small row -> still rial column
    ]
    cols = gm.rial_columns(cells)
    assert ("13", 23) in cols
    assert ("14", 44) in cols
    assert ("13", 13) not in cols
    assert ("14", 4) not in cols


def test_note_cell_counts_dual_headline(gm):
    cells = [
        _nc("13", 13, 62814143),
        _nc("13", 23, 62814141756969),
        _nc("14", 4, 979221),
        _nc("14", 44, 979221631085),
        _nc("13", 13, None, ref_error=True),  # #REF! excluded from both
    ]
    rial = gm.rial_columns(cells)
    a, b = gm.note_cell_counts(cells, rial)
    assert b == 4  # all non-REF numeric cells
    assert a == 2  # only the two MR columns
    assert a < b


def test_rial_threshold_separates_mr_from_rial(gm):
    # The largest official MR figure (BS assets ~7.3e8) stays below 1e9.
    assert gm.rial_columns([_nc("x", 1, 733740637)]) == set()
    assert gm.rial_columns([_nc("x", 1, 1_000_000_000)]) == {("x", 1)}


def test_note_source_data_classes():
    doc = json.loads((ROOT / "tools" / "golden_note_source.json").read_text(encoding="utf-8"))[
        "1404"
    ]
    ns = doc["note_source"]
    assert ns["6"] == "L" and ns["7"] == "L"  # pure-ledger expense notes
    assert ns["22"] == "M"  # restatement = manual
    assert ns["23"] == "D"  # ops cash reconciliation = derived
    assert ns["26"] == "M"  # FX position = manual
    assert doc["sheet_note"]["13"] == "7"  # tab 13 prints note 7


def test_matrix_1404_dual_headline_numbers():
    # Regression lock on the redefined denominators (Q0-3): visible-MR (الف)
    # drops the raw-rial duplicate columns; all (ب) keeps them. Matched = 28 (Q4 CF).
    golden = json.loads(
        (ROOT / "tests" / "golden" / "official_1404.json").read_text(encoding="utf-8")
    )
    gm = _load("golden_matrix", ROOT / "tools" / "golden_matrix.py")
    rial = gm.rial_columns(golden["note_cells"])
    a, b = gm.note_cell_counts(golden["note_cells"], rial)
    assert b == 5329
    assert a == 3457
    assert a < b
