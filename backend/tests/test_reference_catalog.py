import hashlib
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from aram_backend.services.reference_catalog import reference_catalog, reference_workbook


def test_catalog_is_number_free_source_bound_and_explicitly_partial():
    data = reference_catalog()
    root = Path(__file__).resolve().parents[2]
    assert (
        hashlib.sha256((root / data["source"]["path"]).read_bytes()).hexdigest()
        == data["source"]["sha256"]
    )
    assert data["coverage"] == {
        "root_headings": 50,
        "named_children": 24,
        "complete_subnotes": False,
    }
    assert len(data["nodes"]) == 74
    assert len({n["key"] for n in data["nodes"]}) == 74
    assert all(n["assigned_number"] is None for n in data["nodes"])
    assert next(n for n in data["nodes"] if n["key"] == "revenue/services")["parent"] == "revenue"
    assert next(n for n in data["nodes"] if n["key"] == "ppe")["source_page"] == 36


def test_reference_export_does_not_assign_numbers_or_claim_legacy_import_compatibility():
    wb = load_workbook(BytesIO(reference_workbook()))
    rows = list(wb["ReferenceTopics"].values)
    assert rows[0][5] == "assigned_number"
    assert len(rows) == 75 and all(r[5] is None for r in rows[1:])
    assert "Mappings" not in wb.sheetnames
    assert "Guide" in wb.sheetnames
    wb.close()


def test_authenticated_api_returns_reference_only_without_financial_writes(api_client):
    response = api_client.get("/api/v1/reference-catalog")
    assert response.status_code == 200 and len(response.json()["nodes"]) == 74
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
