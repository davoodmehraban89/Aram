"""Phase 7: users/roles, controlled reopen/lock, backup integrity, audit API."""

from __future__ import annotations

import pytest

from aram_backend.models import FiscalYearStatus, UserRole
from aram_backend.services.approval import approve_year
from aram_backend.services.audit import verify_chain
from aram_backend.services.backup import BackupError, create_backup, verify_backup
from aram_backend.services.reopen import (
    ReopenError,
    approve_reopen,
    lock_year,
    reopen_year,
    request_reopen,
)
from aram_backend.services.users import (
    AuthorizationError,
    UserError,
    authenticate,
    create_user,
    require_role,
    set_active,
)
from conftest import login, make_user
from test_approval_gate import _balanced


# --------------------------------------------------------------------- users
class TestUsers:
    def test_create_and_authenticate(self, session):
        create_user(session, username="alice", password="supersecret", role=UserRole.REVIEWER)
        user = authenticate(session, username="alice", password="supersecret")
        assert user.role == UserRole.REVIEWER
        assert user.password_hash != "supersecret"  # never plaintext
        assert len(user.salt) == 32

    def test_wrong_password_rejected(self, session):
        create_user(session, username="bob", password="supersecret")
        with pytest.raises(UserError):
            authenticate(session, username="bob", password="wrong-password")

    def test_duplicate_username_rejected(self, session):
        create_user(session, username="carol", password="supersecret")
        with pytest.raises(UserError):
            create_user(session, username="carol", password="anothersecret")

    def test_short_password_rejected(self, session):
        with pytest.raises(UserError):
            create_user(session, username="dave", password="short")

    def test_inactive_user_cannot_authenticate(self, session):
        create_user(session, username="erin", password="supersecret")
        set_active(session, username="erin", active=False)
        with pytest.raises(UserError):
            authenticate(session, username="erin", password="supersecret")

    def test_require_role_gate(self, session):
        create_user(session, username="prep", password="supersecret", role=UserRole.PREPARER)
        create_user(session, username="admin", password="supersecret", role=UserRole.ADMIN)
        require_role(session, username="admin", allowed={UserRole.ADMIN})
        with pytest.raises(AuthorizationError):
            require_role(session, username="prep", allowed={UserRole.ADMIN})
        with pytest.raises(AuthorizationError):
            require_role(session, username="ghost", allowed={UserRole.ADMIN})


# --------------------------------------------------------------- reopen/lock
class TestReopenLock:
    def _locked(self, session):
        year, _ = _balanced(session)
        assert approve_year(session, year.id).approved
        lock_year(session, year.id, actor="admin")
        assert year.status == FiscalYearStatus.LOCKED
        return year

    def test_full_reopen_workflow(self, session):
        year = self._locked(session)
        req = request_reopen(session, year.id, reason="اصلاح طبقه‌بندی", requested_by="prep")
        assert req.status == "pending"
        # Reopen before approval is refused.
        with pytest.raises(ReopenError):
            reopen_year(session, year.id, actor="admin")
        approve_reopen(session, req.id, approved_by="admin")
        reopen_year(session, year.id, actor="admin")
        assert year.status == FiscalYearStatus.APPROVED
        assert verify_chain(session)

    def test_request_on_non_locked_fails(self, session):
        year, _ = _balanced(session)  # Draft
        with pytest.raises(ReopenError):
            request_reopen(session, year.id, reason="x", requested_by="prep")

    def test_lock_requires_approved(self, session):
        year, _ = _balanced(session)  # Draft
        with pytest.raises(ReopenError):
            lock_year(session, year.id, actor="admin")

    def test_reopen_requires_reason(self, session):
        year = self._locked(session)
        with pytest.raises(ReopenError):
            request_reopen(session, year.id, reason="   ", requested_by="prep")

    def test_locked_year_is_immutable(self, session):
        year = self._locked(session)
        from aram_backend.models import NoteDefinition

        note = NoteDefinition(
            year_id=year.id,
            note_number="99",
            title="x",
            configuration_json={"statement": "BS", "section": "Assets"},
        )
        session.add(note)
        with pytest.raises(ValueError):
            session.flush()
        session.rollback()


# -------------------------------------------------------------------- backup
class TestBackup:
    def test_create_and_verify(self, session, tmp_path):
        year, _ = _balanced(session)
        approve_year(session, year.id)
        session.commit()
        store = tmp_path / "store"
        store.mkdir()
        (store / "ab").mkdir()
        (store / "ab" / "cd").write_bytes(b"source-bytes")
        dest = tmp_path / "backup"
        manifest = create_backup(session, dest, store_root=store)
        assert manifest["audit_chain_valid"] is True
        assert manifest["source_store_sha256"]
        result = verify_backup(dest)
        assert result["valid"] is True
        assert result["source_files"] == 1

    def test_tampered_database_detected(self, session, tmp_path):
        year, _ = _balanced(session)
        approve_year(session, year.id)
        session.commit()
        store = tmp_path / "store"
        store.mkdir()
        dest = tmp_path / "backup"
        create_backup(session, dest, store_root=store)
        # Corrupt the backed-up database bytes.
        db = dest / "aram.db"
        db.write_bytes(db.read_bytes() + b"tamper")
        with pytest.raises(BackupError):
            verify_backup(dest)

    def test_non_empty_destination_refused(self, session, tmp_path):
        store = tmp_path / "store"
        store.mkdir()
        dest = tmp_path / "backup"
        dest.mkdir()
        (dest / "existing").write_text("x")
        with pytest.raises(BackupError):
            create_backup(session, dest, store_root=store)


# ----------------------------------------------------------------- admin API
class TestAdminApi:
    """R1 (booklet 2.1): the api_client fixture is already logged in as the
    bootstrap admin ``root``; identity never comes from a request body."""

    def test_bootstrap_happens_once_and_forces_admin(self, anon_client):
        r = anon_client.post(
            "/api/v1/users",
            json={"username": "root", "password": "supersecret", "role": "preparer"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["role"] == "admin"  # bootstrap forces admin
        # A second attempt is no longer a bootstrap: it needs an ADMIN session.
        again = anon_client.post(
            "/api/v1/users", json={"username": "second", "password": "supersecret"}
        )
        assert again.status_code == 401

    def test_login_issues_a_token_and_role_gate_uses_the_session(self, api_client):
        r = api_client.post(
            "/api/v1/auth/login", json={"username": "root", "password": "supersecret"}
        )
        assert r.status_code == 200
        assert r.json()["role"] == "admin"
        assert len(r.json()["token"]) >= 40  # 256-bit random token
        # bad login
        r = api_client.post(
            "/api/v1/auth/login", json={"username": "root", "password": "nope"}
        )
        assert r.status_code == 401
        # admin can create a preparer (no actor field anywhere)
        r = api_client.post(
            "/api/v1/users",
            json={"username": "prep", "password": "supersecret", "role": "preparer"},
        )
        assert r.status_code == 200
        # the preparer's own session cannot create users, even claiming actor=root
        prep_token = login(api_client, "prep", "supersecret")
        r = api_client.post(
            "/api/v1/users",
            json={"username": "x", "password": "supersecret", "actor": "root"},
            headers={"Authorization": f"Bearer {prep_token}"},
        )
        assert r.status_code == 403

    def test_approve_role_gated_by_session(self, api_client):
        make_user(api_client, "prep", "preparer")
        year_id = api_client.post(
            "/api/v1/companies", json={"code": "RG", "name": "شرکت", "year": 1404}
        ).json()["year_id"]
        # Preparer is refused by the role gate (403) before controls even run.
        prep_token = login(api_client, "prep", "supersecret")
        r = api_client.post(
            f"/api/v1/years/{year_id}/approve",
            json={"actor": "root"},
            headers={"Authorization": f"Bearer {prep_token}"},
        )
        assert r.status_code == 403, r.text
        # Admin passes the role gate (controls may still block, but never 403).
        login(api_client, "root", "supersecret")
        r = api_client.post(f"/api/v1/years/{year_id}/approve")
        assert r.status_code == 200, r.text

    def test_approve_is_impossible_without_users(self, anon_client):
        """The old "no users -> approval allowed" shortcut is gone (R1)."""
        r = anon_client.post("/api/v1/years/1/approve", json={"actor": "anyone"})
        assert r.status_code == 401

    def test_audit_endpoint_chain_valid(self, api_client):
        r = api_client.get("/api/v1/audit/verify")
        assert r.status_code == 200
        assert r.json()["chain_valid"] is True
        r = api_client.get("/api/v1/audit")
        actions = {e["action"] for e in r.json()["entries"]}
        assert "user.create" in actions
        assert "auth.login" in actions
