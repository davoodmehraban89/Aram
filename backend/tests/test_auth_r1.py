"""R1 (booklet 2.1) — real authentication: acceptance evidence.

Every test here maps to a line of the R1 acceptance table in the PR report:
forged actor, missing token, wrong role, hashed-only storage, expiry, logout,
lockout, PBKDF2 work factor, backup confinement, and the desktop one-time token.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from aram_backend.auth import LaunchGuard
from aram_backend.database import get_session
from aram_backend.desktop import create_desktop_app, initialize_database
from aram_backend.main import app as main_app
from aram_backend.models import AuthSession, User, UserRole
from aram_backend.services.backup import BackupError, confine_dest, create_backup
from aram_backend.services.users import (
    MAX_FAILED_LOGINS,
    PBKDF2_ROUNDS,
    AuthenticationError,
    UserError,
    authenticate,
    create_user,
    hash_password,
    issue_session,
    resolve_session,
    set_active,
    token_hash,
)
from conftest import login, make_user

# Routes that must work before a session exists — and nothing else.
PUBLIC = {("GET", "/api/v1/health"), ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/launch")}


def _all_routes(routes):
    """Flatten included routers (this FastAPI wraps them in _IncludedRouter)."""
    from fastapi.routing import APIRoute

    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _all_routes(route.original_router.routes)
        elif hasattr(route, "routes"):
            yield from _all_routes(route.routes)


def _db(api_client):
    """Borrow a session from the app's overridden dependency (test-only)."""
    override = api_client.app.dependency_overrides[get_session]
    generator = override()
    return next(generator), generator


# ------------------------------------------------------- forged actor / 401
def test_forged_actor_admin_without_a_session_is_rejected(anon_client):
    """The headline R1 attack: claim to be admin in the body, send no token."""
    year = anon_client.post("/api/v1/years/1/approve", json={"actor": "admin"})
    assert year.status_code == 401
    assert anon_client.post("/api/v1/years/1/lock", json={"actor": "admin"}).status_code == 401
    assert anon_client.post("/api/v1/backup", json={"dest": "b", "actor": "admin"}).status_code == 401
    assert anon_client.get("/api/v1/users?actor=admin").status_code == 401


def test_forged_actor_admin_with_a_preparer_session_is_forbidden(api_client):
    """A real but low-privileged session cannot escalate by naming an admin."""
    token = make_user(api_client, "prep", "preparer")
    headers = {"Authorization": f"Bearer {token}"}
    r = api_client.post("/api/v1/years/1/approve", json={"actor": "root"}, headers=headers)
    assert r.status_code == 403
    r = api_client.post("/api/v1/backup", json={"dest": "b", "actor": "root"}, headers=headers)
    assert r.status_code == 403
    r = api_client.get("/api/v1/users", headers=headers)
    assert r.status_code == 403


def test_every_route_except_the_public_three_requires_a_session(api_client):
    """No endpoint was forgotten: enumerate the real app and probe each one."""
    api_client.headers.pop("Authorization", None)
    checked = 0
    for route in _all_routes(main_app.routes):
        path = route.path
        if not path.startswith("/api/"):
            continue
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            if (method, path) in PUBLIC:
                continue
            url = path
            for name in ("year_id", "note_id", "mapping_id", "line_id", "request_id", "username"):
                url = url.replace("{" + name + "}", "1")
            response = api_client.request(method, url, json={})
            assert response.status_code == 401, f"{method} {path} -> {response.status_code}"
            checked += 1
    assert checked >= 30  # the whole statement + admin surface, not a sample


def test_reads_require_login_too(anon_client):
    assert anon_client.get("/api/v1/audit").status_code == 401
    assert anon_client.get("/api/v1/audit/verify").status_code == 401
    assert anon_client.get("/api/v1/schema/entities").status_code == 401


def test_no_request_model_still_accepts_an_actor_field():
    """Identity must not be expressible in any request body."""
    from aram_backend import admin_api, statement_api

    for module in (admin_api, statement_api):
        for name in dir(module):
            obj = getattr(module, name)
            if isinstance(obj, type) and issubclass(obj, BaseModel):
                assert "actor" not in obj.model_fields, (
                    f"{module.__name__}.{name} still has an actor field"
                )


# ------------------------------------------------------------- token storage
def test_login_returns_a_256_bit_token_and_stores_only_its_hash(api_client):
    r = api_client.post("/api/v1/auth/login", json={"username": "root", "password": "supersecret"})
    token = r.json()["token"]
    assert len(token) >= 43  # 32 random bytes, base64url
    db, generator = _db(api_client)
    try:
        rows = db.query(AuthSession).all()
        assert rows
        assert all(row.token_hash == token_hash(token) or len(row.token_hash) == 64 for row in rows)
        assert token not in {row.token_hash for row in rows}
        assert db.query(AuthSession).filter_by(token_hash=token_hash(token)).one()
    finally:
        generator.close()


def test_two_logins_issue_different_tokens(api_client):
    a = api_client.post("/api/v1/auth/login", json={"username": "root", "password": "supersecret"})
    b = api_client.post("/api/v1/auth/login", json={"username": "root", "password": "supersecret"})
    assert a.json()["token"] != b.json()["token"]


def test_expired_session_is_refused(api_client):
    token = api_client.post(
        "/api/v1/auth/login", json={"username": "root", "password": "supersecret"}
    ).json()["token"]
    db, generator = _db(api_client)
    try:
        row = db.query(AuthSession).filter_by(token_hash=token_hash(token)).one()
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    finally:
        generator.close()
    r = api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_logout_revokes_the_session(api_client):
    token = login(api_client, "root", "supersecret")
    assert api_client.get("/api/v1/auth/me").status_code == 200
    assert api_client.post("/api/v1/auth/logout").status_code == 200
    r = api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_deactivating_a_user_kills_their_sessions(api_client):
    token = make_user(api_client, "prep", "preparer")
    assert api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    api_client.post("/api/v1/users/prep/active", json={"active": False})
    assert api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_garbage_and_missing_tokens_are_401(api_client):
    assert api_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert api_client.get("/api/v1/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401
    api_client.headers.pop("Authorization", None)
    assert api_client.get("/api/v1/auth/me").status_code == 401


# ------------------------------------------------------------------- lockout
def test_repeated_failures_lock_the_account(api_client):
    for _ in range(MAX_FAILED_LOGINS):
        r = api_client.post("/api/v1/auth/login", json={"username": "root", "password": "wrong"})
        assert r.status_code == 401
    # Even the CORRECT password is refused while the account is locked.
    r = api_client.post("/api/v1/auth/login", json={"username": "root", "password": "supersecret"})
    assert r.status_code == 401
    assert "قفل" in r.json()["detail"]


def test_lock_expires_and_the_counter_resets(api_client):
    for _ in range(MAX_FAILED_LOGINS):
        api_client.post("/api/v1/auth/login", json={"username": "root", "password": "wrong"})
    db, generator = _db(api_client)
    try:
        user = db.query(User).filter_by(username="root").one()
        assert user.locked_until is not None
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    finally:
        generator.close()
    assert login(api_client, "root", "supersecret")
    db, generator = _db(api_client)
    try:
        user = db.query(User).filter_by(username="root").one()
        assert user.failed_login_count == 0
        assert user.locked_until is None
    finally:
        generator.close()


def test_unknown_username_does_not_reveal_itself(api_client):
    known = api_client.post("/api/v1/auth/login", json={"username": "root", "password": "wrong"})
    unknown = api_client.post("/api/v1/auth/login", json={"username": "ghost", "password": "wrong"})
    assert known.status_code == unknown.status_code == 401
    assert known.json()["detail"] == unknown.json()["detail"]


# ------------------------------------------------------------- password work
def test_pbkdf2_work_factor_is_at_least_600k(session):
    assert PBKDF2_ROUNDS >= 600_000
    user = create_user(session, username="alice", password="supersecret")
    session.commit()
    assert user.password_rounds >= 600_000
    assert user.password_hash == hash_password("supersecret", user.salt, PBKDF2_ROUNDS)
    assert user.password_hash != "supersecret"


def test_legacy_200k_hash_is_upgraded_on_first_login(session):
    """Pre-R1 accounts keep working and are silently rehashed to 600k."""
    user = create_user(session, username="legacy", password="supersecret")
    user.password_rounds = 200_000
    user.password_hash = hash_password("supersecret", user.salt, 200_000)
    session.commit()
    assert authenticate(session, username="legacy", password="supersecret").username == "legacy"
    assert user.password_rounds == PBKDF2_ROUNDS
    assert user.password_hash == hash_password("supersecret", user.salt, PBKDF2_ROUNDS)


def test_short_password_still_refused(session):
    with pytest.raises(UserError):
        create_user(session, username="dave", password="short")


# --------------------------------------------------------- session lifecycle
def test_issue_and_resolve_round_trip(session):
    user = create_user(session, username="alice", password="supersecret")
    session.commit()
    token = issue_session(session, user)
    assert resolve_session(session, token).username == "alice"
    with pytest.raises(AuthenticationError):
        resolve_session(session, None)
    with pytest.raises(AuthenticationError):
        resolve_session(session, "not-a-token")


def test_inactive_user_cannot_resolve(session):
    user = create_user(session, username="alice", password="supersecret")
    session.commit()
    token = issue_session(session, user)
    set_active(session, username="alice", active=False)
    session.commit()
    with pytest.raises(AuthenticationError):
        resolve_session(session, token)


# --------------------------------------------------------- audit attribution
def test_audit_actor_is_the_session_user_not_the_body(api_client):
    # Provision the company while authenticated as admin; the reviewer role is
    # intentionally read/approve-only and must not create financial entities.
    year_id = api_client.post(
        "/api/v1/companies", json={"code": "AU", "name": "شرکت", "year": 1404}
    ).json()["year_id"]
    make_user(api_client, "reviewer1", "reviewer")
    login(api_client, "reviewer1", "supersecret")
    api_client.post(f"/api/v1/years/{year_id}/approve", json={"actor": "root"})
    entries = api_client.get("/api/v1/audit").json()["entries"]
    approve_entries = [e for e in entries if e["action"] == "approve"]
    assert approve_entries
    assert all(e["actor"] == "reviewer1" for e in approve_entries)


# ------------------------------------------------------------ backup confine
def test_backup_destination_outside_the_data_folder_is_refused(tmp_path):
    store = tmp_path / "data" / "source_store"
    store.mkdir(parents=True)
    with pytest.raises(BackupError):
        confine_dest("/etc/aram-backup", store_root=store)
    with pytest.raises(BackupError):
        confine_dest("../../escape", store_root=store)
    with pytest.raises(BackupError):
        confine_dest(tmp_path / "elsewhere" / "b", store_root=store)


def test_backup_destination_inside_the_data_folder_is_allowed(tmp_path):
    store = tmp_path / "data" / "source_store"
    store.mkdir(parents=True)
    assert confine_dest("backup-1", store_root=store) == tmp_path / "data" / "backup-1"


def test_symlink_escape_is_refused(tmp_path):
    store = tmp_path / "data" / "source_store"
    store.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "data" / "link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(BackupError):
        confine_dest("link/backup", store_root=store)


def test_backup_api_rejects_an_escaping_destination(api_client, tmp_path, monkeypatch):
    from aram_backend.config import Settings

    monkeypatch.setattr(
        "aram_backend.admin_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    (tmp_path / "store").mkdir(exist_ok=True)
    r = api_client.post("/api/v1/backup", json={"dest": "/tmp/aram-escape"})
    assert r.status_code == 422
    assert "پوشهٔ داده" in r.json()["detail"]


def test_create_backup_service_confines_too(session, tmp_path):
    store = tmp_path / "data" / "store"
    store.mkdir(parents=True)
    with pytest.raises(BackupError):
        create_backup(session, tmp_path / "outside", store_root=store)


# ------------------------------------------------------- desktop launch token
@pytest.fixture
def desktop(tmp_path):
    from aram_backend.database import reconfigure

    data_dir = tmp_path / "aram-data"
    initialize_database(data_dir)
    reconfigure(f"sqlite:///{data_dir / 'aram.db'}")
    app = create_desktop_app()
    with TestClient(app) as client:
        yield client, app


def test_desktop_api_is_closed_without_the_launcher_grant(desktop):
    client, _ = desktop
    assert client.get("/api/v1/health").status_code == 200  # readiness stays open
    assert client.post(
        "/api/v1/users", json={"username": "evil", "password": "supersecret"}
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login", json={"username": "root", "password": "supersecret"}
    ).status_code == 401


def test_desktop_one_time_token_is_single_use(desktop):
    client, app = desktop
    token = app.state.launch_token
    first = client.post("/api/v1/auth/launch", json={"token": token})
    assert first.status_code == 200
    grant = first.json()["grant"]
    # Replaying the same launch token cannot mint a second grant.
    assert client.post("/api/v1/auth/launch", json={"token": token}).status_code == 401
    client.headers.update({"X-Aram-Launch": grant})
    assert client.post(
        "/api/v1/users", json={"username": "root", "password": "supersecret"}
    ).status_code == 200


def test_desktop_wrong_grant_is_refused(desktop):
    client, app = desktop
    client.post("/api/v1/auth/launch", json={"token": app.state.launch_token})
    client.headers.update({"X-Aram-Launch": "forged-grant"})
    assert client.post(
        "/api/v1/users", json={"username": "evil", "password": "supersecret"}
    ).status_code == 401


def test_launch_guard_rejects_a_wrong_token():
    guard = LaunchGuard()
    token = guard.arm()
    with pytest.raises(AuthenticationError):
        guard.exchange("wrong")
    grant = guard.exchange(token)
    guard.check(grant)
    with pytest.raises(AuthenticationError):
        guard.check("wrong")
    with pytest.raises(AuthenticationError):
        guard.exchange(token)


def test_launch_token_is_not_accepted_as_a_query_parameter(desktop):
    """The token travels in the URL fragment, so it never reaches the server."""
    client, app = desktop
    r = client.get(f"/api/v1/health?launch={app.state.launch_token}")
    assert r.status_code == 200
    assert client.post(
        "/api/v1/users", json={"username": "evil", "password": "supersecret"}
    ).status_code == 401


# ------------------------------------------------------------- misc surfaces
def test_sqlite_database_never_stores_a_plaintext_token(api_client, tmp_path):
    token = login(api_client, "root", "supersecret")
    db, generator = _db(api_client)
    try:
        url = db.get_bind().url
    finally:
        generator.close()
    conn = sqlite3.connect(url.database)
    try:
        rows = conn.execute("SELECT token_hash FROM auth_sessions").fetchall()
    finally:
        conn.close()
    assert rows
    assert all(token not in row[0] for row in rows)


def test_role_change_takes_effect_on_the_next_request(api_client):
    token = make_user(api_client, "prep", "preparer")
    headers = {"Authorization": f"Bearer {token}"}
    assert api_client.get("/api/v1/users", headers=headers).status_code == 403
    api_client.post("/api/v1/users/prep/role", json={"role": "admin"})
    assert api_client.get("/api/v1/users", headers=headers).status_code == 200


def test_user_roles_are_unchanged(session):
    assert {r.value for r in UserRole} == {"admin", "reviewer", "preparer"}
