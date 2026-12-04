"""Phase 8 desktop entrypoint: local DB init, triggers, loopback API serving."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from aram_backend.database import reconfigure
from aram_backend.desktop import create_desktop_app, default_data_dir, initialize_database


def test_initialize_database_creates_schema_and_triggers(tmp_path):
    data_dir = tmp_path / "aram-data"
    initialize_database(data_dir)
    assert (data_dir / "aram.db").exists()
    assert (data_dir / "source_store").is_dir()
    conn = sqlite3.connect(str(data_dir / "aram.db"))
    try:
        triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
    assert "ledger_balances" in tables
    assert "users" in tables
    assert any(t.startswith("aram_lock_") for t in triggers)
    assert "aram_audit_update" in triggers
    # Idempotent: a second init must not fail.
    initialize_database(data_dir)


def test_desktop_app_serves_health_and_api(tmp_path):
    data_dir = tmp_path / "aram-data"
    initialize_database(data_dir)
    reconfigure(f"sqlite:///{data_dir / 'aram.db'}")
    app = create_desktop_app()
    with TestClient(app) as client:
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        # R1: without the launcher grant even the local API refuses to serve.
        assert client.post("/api/v1/users", json={"username": "a", "password": "supersecret"}).status_code == 401
        grant = client.post(
            "/api/v1/auth/launch", json={"token": app.state.launch_token}
        ).json()["grant"]
        client.headers.update({"X-Aram-Launch": grant})
        # End-to-end through the desktop app's local DB, bootstrap + real login.
        r = client.post("/api/v1/users", json={"username": "root", "password": "supersecret"})
        assert r.status_code == 200, r.text
        token = client.post(
            "/api/v1/auth/login", json={"username": "root", "password": "supersecret"}
        ).json()["token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        r = client.post("/api/v1/companies", json={"code": "D1", "name": "شرکت", "year": 1404})
        assert r.status_code == 200, r.text
        assert r.json()["year"] == 1404


def test_default_data_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("ARAM_DATA_DIR", str(tmp_path / "custom"))
    assert default_data_dir() == tmp_path / "custom"
