"""R5 (booklet 2.1): the C-01 exception registry is internally consistent and
anchored to the real committed source — no invented values.

The registry ``docs/c01_exceptions.json`` records the six source rows that fail
C-01 (opening + debit - credit - closing = 0) for fiscal 1404. These tests prove
the recorded arithmetic is exactly what ``check_c01`` computes, the three
offsetting pairs net to zero, the year is unapprovable until the owner resolves
them, and the source SHA-256 matches the committed workbook.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from aram_backend.domain.controls import BalanceRow, check_c01

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "docs" / "c01_exceptions.json"


def _doc() -> dict:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def test_registry_structure():
    d = _doc()
    assert d["schema"] == "aram-c01-exceptions-1"
    assert d["control"]["code"] == "C-01"
    assert d["control"]["severity"] == "ERROR"
    assert d["control"]["blocks_approval"] is True
    assert d["source"]["year"] == 1404
    assert d["source"]["sheet"] == "Source"
    assert len(d["exceptions"]) == 6
    assert len(d["pairs"]) == 3
    assert d["summary"]["violating_rows"] == 6
    assert d["summary"]["status"] == "UNAPPROVABLE"


def test_recorded_residuals_equal_the_equation():
    for e in _doc()["exceptions"]:
        resid = e["opening"] + e["debit"] - e["credit"] - e["closing"]
        assert resid == e["residual"], e["source_row"]
        # Direct-to-closing adjustments: no movement, residual = -closing.
        assert e["opening"] == 0 and e["debit"] == 0 and e["credit"] == 0
        assert e["residual"] == -e["closing"]
        assert e["statement_balance"] == e["closing"]
        assert e["raw_xlsx_cells"]["CLOSING"] == e["closing"]


def test_check_c01_flags_exactly_the_recorded_rows():
    """Reconstruct BalanceRows from the registry; C-01 must flag exactly these six."""
    d = _doc()
    rows = [
        BalanceRow(
            row_number=e["source_row"],
            account_code=e["account_full_code"],
            opening=Decimal(e["opening"]),
            debit=Decimal(e["debit"]),
            credit=Decimal(e["credit"]),
            closing=Decimal(e["closing"]),
            statement_balance=Decimal(e["statement_balance"]),
            source_note=e["source_note"],
        )
        for e in d["exceptions"]
    ]
    result = check_c01(rows)
    assert result.passed is False
    assert result.severity == "ERROR"
    recorded = {str(e["source_row"]) for e in d["exceptions"]}
    assert set(result.affected) == recorded


def test_offsetting_pairs_net_to_zero():
    d = _doc()
    resid = {e["source_row"]: e["residual"] for e in d["exceptions"]}
    for pair in d["pairs"]:
        assert sum(resid[r] for r in pair["rows"]) == 0
        assert pair["net_rial"] == 0
    assert d["summary"]["net_residual_across_pairs_rial"] == 0


def test_source_sha256_anchors_to_committed_workbook():
    d = _doc()
    src = ROOT / d["source"]["file"]
    assert src.exists(), "protected source workbook must be present"
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    assert digest == d["source"]["sha256"]
    assert src.stat().st_size == d["source"]["bytes"]


def test_protected_data_recorded_unchanged():
    d = _doc()
    assert d["protected_data"]["changed"] is False
    assert d["protected_data"]["data_tree"] == "2ef8a512523f62f0cf84c5009f141be2f8a9cb5f"  # pragma: allowlist secret
    assert d["protected_data"]["samples_tree"] == "00aba54b1dc30485ba9b164c8036a7b4bbe9020e"  # pragma: allowlist secret
