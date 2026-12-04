from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook

import aram_backend.pilot_api as pilot_api
from test_pilot_engine import build_balanced_workbook


def test_meta_exposes_explicit_sign_policy(pilot_client):
    client = pilot_client
    response = client.get("/api/v1/pilot/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["rendered_statements"] == ["BS", "IS"]
    assert body["deferred_statements"] == ["CF", "EQ"]
    assert body["section_policy"]["BS"] == {"Assets": 1, "Liabilities": -1, "Equity": -1}
    assert body["section_policy"]["IS"] == {"Revenue": -1, "Expenses": 1}


def test_legacy_pilot_ui_is_no_longer_served(client):
    """R1 (booklet 2.1): "/" must not serve the legacy in-memory workbench, and
    neither the pilot pages nor its routes are part of the shipped app."""
    root = client.get("/")
    assert root.status_code == 404
    assert "میز کار پایلوت" not in root.text
    assert client.get("/pilot/").status_code == 404
    assert client.get("/pilot/app.js").status_code == 404
    assert client.get("/api/v1/pilot/meta").status_code == 404
    assert client.post("/api/v1/pilot/demo").status_code == 404
    paths = {getattr(route, "path", "") for route in client.app.routes}
    assert not any(path.startswith("/api/v1/pilot") for path in paths)
    assert not any(path.startswith("/pilot") for path in paths)


def test_demo_full_workflow_from_exceptions_to_approved_export(pilot_client):
    client = pilot_client
    created = client.post("/api/v1/pilot/demo")
    assert created.status_code == 200
    body = created.json()
    sid = body["session"]["id"]
    assert body["session"]["source"] == "demo"
    assert body["report"]["status"]["label"] == "INCOMPLETE"
    assert {e["account_code"] for e in body["report"]["exceptions"]} == {"9001", "9002"}
    tb = next(c for c in body["report"]["checks"] if c["code"] == "TRIAL_BALANCE_CLOSED")
    assert tb["passed"] and tb["amount"] == "0"

    # Map the two suspense accounts; coverage and equation close, approval pending.
    for code, statement, section, note in (
        ("9001", "BS", "Assets", "04"),
        ("9002", "BS", "Liabilities", "06"),
    ):
        response = client.put(
            f"/api/v1/pilot/sessions/{sid}/mappings/{code}",
            json={"statement": statement, "section": section, "note_number": note,
                  "actor": "آزمون"},
        )
        assert response.status_code == 200
    body = response.json()
    assert body["report"]["status"]["label"] == "COMPLETE_DRAFT"
    assert body["report"]["totals"]["assets"] == "56000000000"
    assert body["report"]["totals"]["liabilities"] == "22800000000"
    assert body["report"]["totals"]["equity"] == "33000000000"
    assert body["report"]["totals"]["profit"] == "200000000"
    assert all(c["passed"] for c in body["report"]["checks"] if c["code"] != "MAPPINGS_APPROVED")

    # Approve the remaining Draft mappings with reviewer evidence.
    for code, statement, section, note in (
        ("1004", "BS", "Assets", "04"),
        ("9001", "BS", "Assets", "04"),
        ("9002", "BS", "Liabilities", "06"),
    ):
        response = client.put(
            f"/api/v1/pilot/sessions/{sid}/mappings/{code}",
            json={"statement": statement, "section": section, "note_number": note,
                  "approval_status": "Approved", "reviewer": "بازبین آزمون", "actor": "آزمون"},
        )
        assert response.status_code == 200
    body = response.json()
    assert body["report"]["status"]["label"] == "COMPLETE_APPROVED"
    assert len(body["audit_trail"]) == 5
    assert body["audit_trail"][0]["actor"] == "آزمون"

    export = client.get(f"/api/v1/pilot/sessions/{sid}/export.xlsx")
    assert export.status_code == 200
    assert "spreadsheetml" in export.headers["content-type"]
    book = load_workbook(BytesIO(export.content))
    assert "BalanceSheet" in book.sheetnames
    info = {row[0]: row[1] for row in book["Info"].iter_rows(min_row=2, values_only=True)}
    assert info["status"] == "COMPLETE_APPROVED"
    assert info["synthetic_data"].startswith("TRUE")
    assert book["AuditTrail"].max_row == 6
    book.close()

    assert client.delete(f"/api/v1/pilot/sessions/{sid}").status_code == 200
    assert client.get(f"/api/v1/pilot/sessions/{sid}").status_code == 404


def test_upload_valid_workbook_creates_session(pilot_client):
    client = pilot_client
    response = client.post(
        "/api/v1/pilot/sessions",
        files={"file": ("pilot.xlsx", build_balanced_workbook(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["session"]["source"] == "upload"
    assert body["report"]["status"]["label"] == "COMPLETE_APPROVED"
    assert len(body["accounts"]) == 5


def test_upload_invalid_workbook_returns_exact_preflight_issues(pilot_client):
    client = pilot_client
    response = client.post(
        "/api/v1/pilot/sessions", files={"file": ("bad.xlsx", b"not an xlsx")}
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["issues"][0]["code"] == "INVALID_WORKBOOK"


def test_upload_rejects_wrong_extension_and_empty_file(pilot_client):
    client = pilot_client
    response = client.post(
        "/api/v1/pilot/sessions", files={"file": ("data.csv", b"x,y\n1,2")}
    )
    assert response.status_code == 422
    response = client.post(
        "/api/v1/pilot/sessions", files={"file": ("empty.xlsx", b"")}
    )
    assert response.status_code == 422


def test_upload_size_limit_is_enforced(pilot_client, monkeypatch):
    client = pilot_client
    monkeypatch.setattr(pilot_api, "MAX_UPLOAD_BYTES", 8)
    response = client.post(
        "/api/v1/pilot/sessions", files={"file": ("big.xlsx", b"0123456789")}
    )
    assert response.status_code == 413


def test_mapping_validation_is_fail_closed(pilot_client):
    client = pilot_client
    sid = client.post("/api/v1/pilot/demo").json()["session"]["id"]
    base = f"/api/v1/pilot/sessions/{sid}/mappings"
    # Unknown account.
    assert client.put(f"{base}/9999", json={
        "statement": "BS", "section": "Assets", "note_number": "01",
    }).status_code == 404
    # Target that does not exist in Notes.
    assert client.put(f"{base}/9001", json={
        "statement": "BS", "section": "Assets", "note_number": "99",
    }).status_code == 422
    # Approved without reviewer evidence.
    assert client.put(f"{base}/9001", json={
        "statement": "BS", "section": "Assets", "note_number": "04",
        "approval_status": "Approved",
    }).status_code == 422
    # Invalid lifecycle value.
    assert client.put(f"{base}/9001", json={
        "statement": "BS", "section": "Assets", "note_number": "04",
        "approval_status": "Published",
    }).status_code == 422


def test_clear_mapping_reopens_the_exception_queue(pilot_client):
    client = pilot_client
    sid = client.post("/api/v1/pilot/demo").json()["session"]["id"]
    response = client.delete(f"/api/v1/pilot/sessions/{sid}/mappings/1001?actor=tester")
    assert response.status_code == 200
    body = response.json()
    assert body["report"]["status"]["label"] == "INCOMPLETE"
    assert "1001" in {e["account_code"] for e in body["report"]["exceptions"]}
    assert body["audit_trail"][-1]["action"] == "clear_mapping"


def test_unknown_session_is_404_everywhere(pilot_client):
    client = pilot_client
    assert client.get("/api/v1/pilot/sessions/nope").status_code == 404
    assert client.get("/api/v1/pilot/sessions/nope/export.xlsx").status_code == 404
    assert client.delete("/api/v1/pilot/sessions/nope").status_code == 404
    assert client.put("/api/v1/pilot/sessions/nope/mappings/10", json={
        "statement": "BS", "section": "Assets", "note_number": "01",
    }).status_code == 404


def test_health_stays_public_and_schema_needs_a_session(anon_client):
    """R1: /health is the only unauthenticated read; the schema catalog is not."""
    assert anon_client.get("/api/v1/health").json()["status"] == "ok"
    assert anon_client.get("/api/v1/schema/entities").status_code == 401


def test_pilot_router_is_authenticated_wherever_mounted(pilot_client):
    """The legacy router carries the same dependency, so it can never be anonymous."""
    pilot_client.headers.pop("Authorization", None)
    assert pilot_client.get("/api/v1/pilot/meta").status_code == 401
    assert pilot_client.post("/api/v1/pilot/demo").status_code == 401
