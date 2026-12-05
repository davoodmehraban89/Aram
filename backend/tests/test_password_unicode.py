"""Fail-closed malformed-Unicode password handling (port of PR #92 hardening).

A JSON body can carry a lone surrogate (e.g. ``"\\ud800"``). The old
``password_security.py`` (Argon2id era) is gone; the current PBKDF2 path in
``services/users.py`` must reject such input cleanly (UserError → 401/422) rather
than crash with an unhandled ``UnicodeEncodeError`` (500). Valid Unicode passwords
(Persian, emoji) keep working. No silent replacement/ignoring of characters.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from aram_backend.models import User
from aram_backend.services.users import (
    _GENERIC_LOGIN_ERROR,
    UserError,
    authenticate,
    create_user,
    hash_password,
)

# Length >= 8 so it passes the minimum-length check and reaches the encoder.
_SURROGATE = "abcd\ud800efgh"
_VALID_UNICODE = "ValidPassw0rd!🔒"
_VALID_FA = "گذرواژهٔ معتبر ۱۲"
_WRONG_UNICODE = "WrongPassw0rd!🔒"


class TestHashPasswordEncoding:
    def test_lone_surrogate_raises_usererror_not_unicodeencodeerror(self):
        with pytest.raises(UserError):
            hash_password(_SURROGATE, "0" * 32)

    def test_non_str_raises_usererror(self):
        with pytest.raises(UserError):
            hash_password(None, "0" * 32)  # type: ignore[arg-type]

    def test_valid_unicode_hashes_deterministically(self):
        salt = "0" * 32
        assert hash_password(_VALID_UNICODE, salt) == hash_password(_VALID_UNICODE, salt)
        assert hash_password(_VALID_FA, salt) != hash_password(_VALID_UNICODE, salt)


class TestCreateUserEncoding:
    def test_surrogate_password_rejected_and_no_user_created(self, session):
        with pytest.raises(UserError):
            create_user(session, username="u1", password=_SURROGATE)
        session.flush()
        assert session.scalar(select(User).where(User.username == "u1")) is None

    def test_valid_unicode_password_creates_and_authenticates(self, session):
        create_user(session, username="u2", password=_VALID_UNICODE)
        session.flush()
        user = authenticate(session, username="u2", password=_VALID_UNICODE)
        assert user.username == "u2"


class TestAuthenticateEncoding:
    def test_surrogate_existing_user_fails_closed_generic(self, session):
        create_user(session, username="u3", password=_VALID_UNICODE)
        session.flush()
        with pytest.raises(UserError) as exc:
            authenticate(session, username="u3", password=_SURROGATE)
        assert str(exc.value) == _GENERIC_LOGIN_ERROR

    def test_surrogate_unknown_user_fails_closed_generic(self, session):
        # Must not crash the timing-equalization path (user is None).
        with pytest.raises(UserError) as exc:
            authenticate(session, username="ghost", password=_SURROGATE)
        assert str(exc.value) == _GENERIC_LOGIN_ERROR

    def test_wrong_but_valid_password_still_generic(self, session):
        create_user(session, username="u4", password=_VALID_UNICODE)
        session.flush()
        with pytest.raises(UserError) as exc:
            authenticate(session, username="u4", password=_WRONG_UNICODE)
        assert str(exc.value) == _GENERIC_LOGIN_ERROR


def _post_raw_json(client, url, payload):
    # httpx's json= encoder rejects lone surrogates client-side; send the body
    # with ensure_ascii=True so the surrogate travels as the escape "\ud800" and
    # the server's JSON parser reconstructs it — exactly what a hostile client does.
    return client.post(
        url,
        content=json.dumps(payload, ensure_ascii=True).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )


class TestApiFailClosed:
    def test_login_surrogate_fails_closed_not_500(self, api_client):
        # Pydantic v2 rejects the lone surrogate at the boundary (string_unicode);
        # the sanitizing 422 handler must keep it a clean 422, never a 500.
        resp = _post_raw_json(
            api_client, "/api/v1/auth/login", {"username": "root", "password": _SURROGATE}
        )
        assert resp.status_code == 422, resp.text
        assert resp.json()["detail"]  # encodable validation error returned

    def test_create_surrogate_returns_422_not_500(self, api_client):
        resp = _post_raw_json(
            api_client,
            "/api/v1/users",
            {"username": "badunicode", "password": _SURROGATE, "role": "preparer"},
        )
        assert resp.status_code == 422, resp.text

    def test_login_valid_unicode_works(self, api_client):
        # Create a user with a valid Unicode password, then log in with it.
        created = api_client.post(
            "/api/v1/users",
            json={"username": "unicodeuser", "password": _VALID_FA, "role": "preparer"},
        )
        assert created.status_code == 200, created.text
        resp = api_client.post(
            "/api/v1/auth/login",
            json={"username": "unicodeuser", "password": _VALID_FA},
        )
        assert resp.status_code == 200, resp.text
        assert "token" in resp.json()
