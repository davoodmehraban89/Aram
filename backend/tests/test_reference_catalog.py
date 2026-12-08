import hashlib
from copy import deepcopy
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import load_workbook

from aram_backend.services.reference_catalog import (
    reference_catalog,
    reference_workbook,
    validate_catalog,
)


def test_catalog_is_number_free_source_bound_and_explicitly_partial():
    data = reference_catalog()
    root = Path(__file__).resolve().parents[2]
    assert (
        hashlib.sha256((root / data["source"]["path"]).read_bytes()).hexdigest()
        == data["source"]["sha256"]
    )
    assert data["coverage"] == {
        "root_headings": 50,
        "named_children": 69,
        "table_components": 27,
        "table_axes": 2,
        "complete_subnotes": False,
    }
    assert len(data["nodes"]) == 148
    assert len({n["key"] for n in data["nodes"]}) == 148
    assert all(n["assigned_number"] is None for n in data["nodes"])
    assert next(n for n in data["nodes"] if n["key"] == "revenue/services")["parent"] == "revenue"
    assert next(n for n in data["nodes"] if n["key"] == "ppe")["source_page"] == 36


def test_reference_export_does_not_assign_numbers_or_claim_legacy_import_compatibility():
    wb = load_workbook(BytesIO(reference_workbook()))
    rows = list(wb["ReferenceTopics"].values)
    assert rows[0][5] == "assigned_number"
    assert len(rows) == 149 and all(r[5] is None for r in rows[1:])
    assert "Mappings" not in wb.sheetnames
    assert "Guide" in wb.sheetnames
    wb.close()


def test_authenticated_api_returns_reference_only_without_financial_writes(api_client):
    response = api_client.get("/api/v1/reference-catalog")
    assert response.status_code == 200 and len(response.json()["nodes"]) == 148
    assert api_client.get("/api/v1/reference-catalog/export").status_code == 200
    assert api_client.get("/api/v1/periods").json()["periods"] == []


def test_offline_frozen_bundle_path(monkeypatch):
    import sys

    monkeypatch.setattr(sys, "_MEIPASS", str(Path(__file__).resolve().parents[2]), raising=False)
    assert reference_catalog()["catalog_id"] == "audit-1405-manufacturing"


def test_source_tail_and_borrowing_root_are_not_lost():
    nodes = reference_catalog()["nodes"]
    roots = [node for node in nodes if node["parent"] is None]
    assert [node["source_label"] for node in roots] == [str(i) for i in range(1, 51)]
    assert roots[-1]["key"] == "proposed-dividends"
    assert roots[-1]["source_page"] == 79
    borrowing = next(node for node in roots if node["key"] == "borrowings")
    assert borrowing["title"] == "تسهیلات مالی" and borrowing["source_page"] == 55


def test_navigation_is_not_an_accounting_allocation_or_duplicate_identity():
    data = reference_catalog()
    receivable = next(n for n in data["nodes"] if n["key"] == "receivables")
    assert receivable["navigation_keys"] == ["noncurrent-assets", "current-assets"]
    assert len([n for n in data["nodes"] if n["key"] == "receivables"]) == 1
    held = next(n for n in data["nodes"] if n["key"] == "held-for-sale")
    assert held["navigation_keys"] == ["current-assets", "current-liabilities"]
    assert all(n["account_target"] is False for n in data["nodes"])
    sales = next(n for n in data["nodes"] if n["key"] == "revenue/related-split")
    assert sales["aggregation"] == "alternative_analysis"
    land = next(n for n in data["nodes"] if n["key"] == "ppe/land")
    assert land["kind"] == "table_component" and land["source_kind"] == "table_column"
    assert (
        next(n for n in data["nodes"] if n["key"] == "policies/provisions/warranty")["parent"]
        == "policies/provisions"
    )


@pytest.mark.parametrize(
    "change",
    [
        "cycle",
        "orphan",
        "duplicate",
        "number",
        "mapping",
        "coverage",
        "unknown-nav",
        "duplicate-nav",
        "nav-cycle",
        "nav-duplicate",
        "cross-group",
        "child-membership",
        "root-membership",
        "page",
        "kind",
        "root-kind",
        "unknown-group",
    ],
)
def test_invalid_packaged_catalog_is_rejected(change):
    data = deepcopy(reference_catalog())
    root = data["nodes"][0]
    child = next(n for n in data["nodes"] if n["parent"] is not None)
    if change == "cycle":
        child["parent"] = child["key"]
    elif change == "orphan":
        child["parent"] = "missing"
    elif change == "duplicate":
        data["nodes"].append(deepcopy(root))
    elif change == "number":
        root["assigned_number"] = "1"
    elif change == "mapping":
        root["account_target"] = True
    elif change == "coverage":
        data["coverage"]["named_children"] += 1
    elif change == "unknown-nav":
        root["navigation_keys"] = ["absent"]
    elif change == "duplicate-nav":
        root["navigation_keys"] *= 2
    elif change == "nav-cycle":
        data["navigation"][0]["parent"] = data["navigation"][0]["key"]
    elif change == "nav-duplicate":
        data["navigation"].append(deepcopy(data["navigation"][0]))
    elif change == "cross-group":
        child["group"] = "income"
    elif change == "child-membership":
        child["navigation_keys"] = ["general"]
    elif change == "root-membership":
        root["navigation_keys"] = []
    elif change == "page":
        root["source_page"] = 1000
    elif change == "kind":
        child["kind"] = "unknown"
    elif change == "root-kind":
        child["kind"] = "note"
    elif change == "unknown-group":
        root["group"] = "unknown"
    with pytest.raises(ValueError):
        validate_catalog(data)


def test_excel_retains_safety_metadata_and_navigation_separately():
    wb = load_workbook(BytesIO(reference_workbook()))
    rows = list(wb["ReferenceTopics"].values)
    header = rows[0]
    assert header[8:] == ("kind", "source_kind", "aggregation", "navigation_keys", "account_target")
    receivable = next(row for row in rows[1:] if row[1] == "receivables")
    assert receivable[11] == "noncurrent-assets,current-assets" and receivable[12] is False
    assert len(list(wb["Navigation"].values)) == 13
    wb.close()
