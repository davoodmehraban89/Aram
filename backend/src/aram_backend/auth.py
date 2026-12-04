"""The single authentication dependency for every HTTP surface (R1, booklet 2.1).

``current_user`` resolves the ``Authorization: Bearer`` token against the
server-side session table; there is no ``actor`` body field anywhere in the API.
``LaunchGuard`` implements the desktop launcher's one-time local token: armed at
startup, handed to the browser in the URL fragment, exchanged **once** for a grant
kept in sessionStorage. Without that grant no other local process — not even one
running as the same OS user — can call the desktop API. See ADR-030.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from aram_backend.database import get_session
from aram_backend.models import User
from aram_backend.services.users import AuthenticationError, resolve_session

LAUNCH_HEADER = "X-Aram-Launch"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class LaunchGuard:
    """One-time desktop launch token -> single launch grant (process lifetime)."""

    def __init__(self) -> None:
        self._pending: str | None = None
        self._grant: str | None = None

    def arm(self) -> str:
        token = secrets.token_urlsafe(32)
        self._pending = _hash(token)
        self._grant = None
        return token

    @property
    def armed(self) -> bool:
        return self._pending is not None or self._grant is not None

    def exchange(self, token: str) -> str:
        if not self._pending or not hmac.compare_digest(_hash(token or ""), self._pending):
            raise AuthenticationError("توکن راه‌اندازی نامعتبر یا پیش‌تر مصرف شده است.")
        self._pending = None  # single use: a replay cannot mint a second grant
        grant = secrets.token_urlsafe(32)
        self._grant = _hash(grant)
        return grant

    def check(self, grant: str | None) -> None:
        if not self._grant or not hmac.compare_digest(_hash(grant or ""), self._grant):
            raise AuthenticationError("دسترسی محلی مجاز نیست؛ برنامه را از راه‌انداز آرام باز کنید.")


def launch_guard(request: Request) -> LaunchGuard | None:
    return getattr(request.app.state, "launch_guard", None)


def require_launch(request: Request) -> None:
    """No-op in the web app; enforces the launcher grant in the desktop app."""
    guard = launch_guard(request)
    if guard is None:
        return
    try:
        guard.check(request.headers.get(LAUNCH_HEADER))
    except AuthenticationError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def current_user(
    request: Request, session: Session = Depends(get_session)
) -> User:
    """Resolve the caller from the server-side session; 401 when not logged in."""
    try:
        return resolve_session(session, bearer_token(request))
    except AuthenticationError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def optional_user(request: Request, session: Session = Depends(get_session)) -> User | None:
    """Same resolution, but returns None instead of raising.

    Used only by the first-admin bootstrap endpoint, which must stay reachable
    while the database has zero users and must require an ADMIN afterwards.
    """
    try:
        return resolve_session(session, bearer_token(request))
    except AuthenticationError:
        return None


__all__ = [
    "LAUNCH_HEADER", "LaunchGuard", "bearer_token", "current_user",
    "launch_guard", "optional_user", "require_launch",
]
