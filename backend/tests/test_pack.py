"""Pack model validation (booklet 3 B1-01, ADR-038)."""

from __future__ import annotations

from pathlib import Path

import pytest

from aram_backend.domain.pack import (
    DATA_SOURCES,
    TABLE_KINDS,
    PackError,
    load_pack,
    parse_pack,
)

_REPO = Path(__file__).resolve().parents[2]
_DEMO = _REPO / "packs" / "demo-co" / "pack.json"


def _minimal() -> dict:
    return {
        "pack_id": "t",
        "version": "1.0.0",
        "company_label": "Test Co",
        "statements": [
            {
                "statement": "IS",
                "title": "P&L",
                "rows": [
                    {"order": 0, "label": "Revenue", "note": {"internal": "5", "printed": "5"}},
                    {"order": 1, "label": "Total", "is_total": True, "sums": ["5"]},
                ],
            }
        ],
        "notes": [{"printed": "5", "title": "Revenue", "kind": "K1", "source": "L"}],
        "internal_to_printed": {"5": "5"},
    }


def test_demo_pack_loads_and_validates():
    pack = load_pack(_DEMO)
    assert pack.pack_id == "demo-co"
    assert {s.statement for s in pack.statements} == {"BS", "IS", "CF", "EQ"}
    # K-4: internal 18 prints as note 17 (retained earnings), 19 as 18.
    assert pack.internal_to_printed["18"] == "17"
    assert pack.internal_to_printed["19"] == "18"
    assert pack.note_by_printed("17").internal_ids == ("18",)
    assert pack.statement("IS").note_ids() == ("5", "6", "7")


def test_minimal_pack_roundtrip():
    pack = parse_pack(_minimal())
    assert pack.statement("IS").rows[1].is_total
    assert pack.statement("IS").rows[1].sums == ("5",)


def test_rows_sorted_by_order():
    data = _minimal()
    data["statements"][0]["rows"] = [
        {"order": 5, "label": "B", "note": {"internal": "5", "printed": "5"}},
        {"order": 1, "label": "A", "is_total": True},
    ]
    pack = parse_pack(data)
    assert [r.order for r in pack.statement("IS").rows] == [1, 5]


@pytest.mark.parametrize("kind", sorted(TABLE_KINDS))
def test_all_table_kinds_accepted(kind):
    data = _minimal()
    data["notes"][0]["kind"] = kind
    assert parse_pack(data).notes[0].kind == kind


@pytest.mark.parametrize("src", sorted(DATA_SOURCES))
def test_all_data_sources_accepted(src):
    data = _minimal()
    data["notes"][0]["source"] = src
    assert parse_pack(data).notes[0].source == src


def test_bad_table_kind_rejected():
    data = _minimal()
    data["notes"][0]["kind"] = "K99"
    with pytest.raises(PackError, match="kind"):
        parse_pack(data)


def test_bad_source_rejected():
    data = _minimal()
    data["notes"][0]["source"] = "Z"
    with pytest.raises(PackError, match="source"):
        parse_pack(data)


def test_bad_statement_code_rejected():
    data = _minimal()
    data["statements"][0]["statement"] = "XX"
    with pytest.raises(PackError, match="statement code"):
        parse_pack(data)


def test_missing_internal_map_entry_rejected():
    data = _minimal()
    data["internal_to_printed"] = {}
    with pytest.raises(PackError, match="internal_to_printed"):
        parse_pack(data)


def test_duplicate_row_order_rejected():
    data = _minimal()
    data["statements"][0]["rows"].append({"order": 0, "label": "dup"})
    with pytest.raises(PackError, match="duplicate row order"):
        parse_pack(data)


def test_duplicate_printed_note_rejected():
    data = _minimal()
    data["notes"].append({"printed": "5", "title": "dup", "kind": "K1", "source": "L"})
    with pytest.raises(PackError, match="duplicate printed"):
        parse_pack(data)


def test_duplicate_statement_code_rejected():
    data = _minimal()
    data["statements"].append(dict(data["statements"][0]))
    with pytest.raises(PackError, match="duplicate statement"):
        parse_pack(data)


def test_empty_statements_rejected():
    data = _minimal()
    data["statements"] = []
    with pytest.raises(PackError, match="at least one statement"):
        parse_pack(data)


def test_missing_pack_id_rejected():
    data = _minimal()
    data["pack_id"] = ""
    with pytest.raises(PackError, match="pack_id"):
        parse_pack(data)


def test_missing_company_label_rejected():
    data = _minimal()
    data["company_label"] = ""
    with pytest.raises(PackError, match="company_label"):
        parse_pack(data)


def test_note_ref_needs_both_fields():
    data = _minimal()
    data["statements"][0]["rows"][0]["note"] = {"internal": "5"}
    with pytest.raises(PackError, match="internal\\+printed"):
        parse_pack(data)


def test_load_missing_file_raises():
    with pytest.raises(PackError, match="not found"):
        load_pack(_REPO / "packs" / "does-not-exist" / "pack.json")


def test_load_invalid_json_raises(tmp_path):
    bad = tmp_path / "pack.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(PackError, match="invalid JSON"):
        load_pack(bad)
