"""Local user management and role authorization (Phase 7, booklet §7/§12).

Offline desktop identity: usernames + roles, passwords hashed with
PBKDF2-HMAC-SHA256 and a per-user random salt (stdlib only, no new dependency,
no plaintext storage, no runtime network). Sensitive actions are gated by role
and attributed to a username in the hash-chained audit log.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.models import User, UserRole
from aram_backend.services.audit import append_entry

_PBKDF2_ROUNDS = 200_000


class UserError(ValueError):
    """Raised when a user operation cannot be performed safely."""


class AuthorizationError(PermissionError):
    """Raised when an actor lacks the role required for an action."""


def _hash_password(password: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ROUNDS
    )
    return digest.hex()


def create_user(
    session: Session,
    *,
    username: str,
    password: str,
    role: UserRole = UserRole.PREPARER,
    display_name: str = "",
    actor: str = "",
) -> User:
    username = username.strip()
    if not username:
        raise UserError("username is required")
    if len(password) < 8:
        raise UserError("password must be at least 8 characters")
    existing = session.scalar(select(User).where(User.username == username))
    if existing is not None:
        raise UserError(f"username '{username}' already exists")
    salt = secrets.token_hex(16)
    user = User(
        username=username,
        display_name=display_name or username,
        role=role,
        salt=salt,
        password_hash=_hash_password(password, salt),
    )
    session.add(user)
    session.flush()
    append_entry(
        session,
        action="user.create",
        actor=actor,
        payload={"username": username, "role": role.value},
    )
    return user


def authenticate(session: Session, *, username: str, password: str) -> User:
    user = session.scalar(select(User).where(User.username == username.strip()))
    if user is None or not user.active:
        raise UserError("invalid credentials")
    candidate = _hash_password(password, user.salt)
    if not hmac.compare_digest(candidate, user.password_hash):
        raise UserError("invalid credentials")
    return user


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.username)).all())


def set_role(session: Session, *, username: str, role: UserRole, actor: str = "") -> User:
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        raise UserError(f"user '{username}' not found")
    user.role = role
    session.flush()
    append_entry(
        session,
        action="user.set_role",
        actor=actor,
        payload={"username": username, "role": role.value},
    )
    return user


def set_active(session: Session, *, username: str, active: bool, actor: str = "") -> User:
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        raise UserError(f"user '{username}' not found")
    user.active = active
    session.flush()
    append_entry(
        session,
        action="user.set_active",
        actor=actor,
        payload={"username": username, "active": active},
    )
    return user


def require_role(session: Session, *, username: str, allowed: set[UserRole]) -> User:
    """Return the active user iff their role is in ``allowed``; else raise.

    An empty/unknown username is rejected. This is the single authorization gate
    for sensitive actions (approve, reopen, lock, user management, backup).
    """
    user = session.scalar(select(User).where(User.username == username.strip()))
    if user is None or not user.active:
        raise AuthorizationError("actor is not an active user")
    if user.role not in allowed:
        raise AuthorizationError(f"role '{user.role.value}' is not permitted for this action")
    return user


__all__ = [
    "UserError",
    "AuthorizationError",
    "create_user",
    "authenticate",
    "list_users",
    "set_role",
    "set_active",
    "require_role",
]
