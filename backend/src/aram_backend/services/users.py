"""Local identity: password hashing, login lockout, and server-side sessions.

R1 (booklet 2.1): identity is established **only** here. A login issues a random
256-bit bearer token; the database stores its SHA-256 hash, never the token. No
endpoint may accept a client-supplied ``actor`` string as proof of identity.

Hashing: PBKDF2-HMAC-SHA256 with a per-user 128-bit salt. Argon2 is not available
in the offline install (no new runtime dependency is permitted), so the work
factor is 600,000 iterations — see ADR-030. Legacy 200,000-round hashes are still
verifiable and are transparently rehashed on the first successful login.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from aram_backend.models import AuthSession, User, UserRole
from aram_backend.services.audit import append_entry

# --- conservative parameters fixed by ADR-030 (booklet 2.1, R1) --------------
PBKDF2_ROUNDS = 600_000
LEGACY_PBKDF2_ROUNDS = 200_000
SESSION_TTL = timedelta(hours=8)
MAX_FAILED_LOGINS = 5
LOCKOUT_DURATION = timedelta(minutes=15)
MIN_PASSWORD_LENGTH = 8
TOKEN_BYTES = 32  # 256 bits

_GENERIC_LOGIN_ERROR = "نام کاربری یا گذرواژه نادرست است."
# Fixed salt used to burn the same work factor when the username is unknown, so
# response time does not reveal whether an account exists.
_TIMING_SALT = "0" * 32


class UserError(ValueError):
    """Raised for invalid user input or failed authentication."""


class AuthorizationError(PermissionError):
    """Raised when an authenticated user lacks the required role."""


class AuthenticationError(PermissionError):
    """Raised when a bearer token is missing, unknown, expired, or revoked."""


def _aware(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat stored times as UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _encode_password(password: str) -> bytes:
    """Encode a password strictly, failing closed on malformed Unicode.

    A JSON request body can carry a lone surrogate (e.g. ``"\\ud800"``); Python
    keeps it in the ``str`` and ``str.encode("utf-8")`` then raises
    ``UnicodeEncodeError``, which would surface as an unhandled 500. Reject it as
    invalid input instead (port of the PR #92 hardening to the current PBKDF2
    path; the old ``password_security.py`` module no longer exists). No silent
    replacement/ignoring of characters — that could merge distinct passwords.
    """
    if not isinstance(password, str):
        raise UserError("گذرواژه نامعتبر است.")
    try:
        return password.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise UserError("گذرواژه نامعتبر است.") from exc


def hash_password(password: str, salt: str, rounds: int = PBKDF2_ROUNDS) -> str:
    """PBKDF2-HMAC-SHA256. ``salt`` is hex, decoded exactly as in Phase 7 so that
    pre-R1 hashes stay verifiable and are upgraded on first login. Malformed
    Unicode is rejected via :func:`_encode_password` (never a 500)."""
    return hashlib.pbkdf2_hmac(
        "sha256", _encode_password(password), bytes.fromhex(salt), rounds
    ).hex()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _find(session: Session, username: str) -> User | None:
    return session.scalar(select(User).where(User.username == username))


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.username)).all())


def create_user(
    session: Session,
    *,
    username: str,
    password: str,
    role: UserRole = UserRole.PREPARER,
    display_name: str = "",
    actor: str = "",
) -> User:
    """Create a user. ``actor`` is the *authenticated* username, for the audit log
    only — it is never accepted from a request body."""
    username = username.strip()
    if not username or len(username) > 64:
        raise UserError("نام کاربری باید بین ۱ و ۴ نویسه باشد.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"گذرواژه باید دست‌کم {MIN_PASSWORD_LENGTH} نویسه باشد.")
    if _find(session, username) is not None:
        raise UserError("این نام کاربری پیش‌تر ثبت شده است.")
    salt = secrets.token_hex(16)
    user = User(
        username=username,
        display_name=display_name or username,
        role=role,
        password_hash=hash_password(password, salt),
        salt=salt,
        password_rounds=PBKDF2_ROUNDS,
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
    """Verify credentials, enforcing lockout; return the user or raise UserError."""
    now = datetime.now(UTC)
    # Fail closed on malformed Unicode with the *generic* login error (no 500,
    # no oracle): a lone-surrogate password must not crash the timing-equalization
    # path below nor reveal whether the account exists.
    if not isinstance(password, str):
        raise UserError(_GENERIC_LOGIN_ERROR)
    try:
        password.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise UserError(_GENERIC_LOGIN_ERROR) from exc
    user = _find(session, username.strip())
    if user is None:
        hash_password(password, _TIMING_SALT)
        raise UserError(_GENERIC_LOGIN_ERROR)
    if user.locked_until is not None:
        if _aware(user.locked_until) > now:
            raise UserError("حساب به‌دلیل تلاش‌های ناموفق موقتاً قفل است؛ بعداً دوباره تلاش کنید.")
        user.locked_until = None
        user.failed_login_count = 0
    if not user.active:
        raise UserError("حساب کاربری غیرفعال است.")

    rounds = user.password_rounds or LEGACY_PBKDF2_ROUNDS
    candidate = hash_password(password, user.salt, rounds)
    if not hmac.compare_digest(candidate, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.locked_until = now + LOCKOUT_DURATION
            append_entry(
                session,
                action="auth.locked",
                actor=user.username,
                payload={"failed_attempts": user.failed_login_count},
            )
        session.commit()
        raise UserError(_GENERIC_LOGIN_ERROR)

    user.failed_login_count = 0
    user.locked_until = None
    if rounds < PBKDF2_ROUNDS:
        # Transparent upgrade of a legacy hash while we still hold the plaintext.
        user.salt = secrets.token_hex(16)
        user.password_hash = hash_password(password, user.salt)
        user.password_rounds = PBKDF2_ROUNDS
        append_entry(
            session,
            action="auth.rehash",
            actor=user.username,
            payload={"rounds": PBKDF2_ROUNDS},
        )
    session.commit()
    return user


def issue_session(session: Session, user: User) -> str:
    """Create a server-side session and return the plaintext token exactly once."""
    token = secrets.token_urlsafe(TOKEN_BYTES)
    session.add(
        AuthSession(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=datetime.now(UTC) + SESSION_TTL,
        )
    )
    append_entry(session, action="auth.login", actor=user.username, payload={})
    session.commit()
    return token


def resolve_session(session: Session, token: str | None) -> User:
    """Map a bearer token to its active user, or raise AuthenticationError."""
    if not token:
        raise AuthenticationError("ورود لازم است.")
    row = session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    if row is None or row.revoked or _aware(row.expires_at) <= datetime.now(UTC):
        raise AuthenticationError("نشست نامعتبر یا منقضی است؛ دوباره وارد شوید.")
    user = session.get(User, row.user_id)
    if user is None or not user.active:
        raise AuthenticationError("نشست نامعتبر یا منقضی است؛ دوباره وارد شوید.")
    return user


def revoke_session(session: Session, token: str | None) -> bool:
    """Log out: revoke the presented session. Returns True when one was revoked."""
    if not token:
        return False
    row = session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    if row is None or row.revoked:
        return False
    row.revoked = True
    user = session.get(User, row.user_id)
    append_entry(session, action="auth.logout", actor=user.username if user else "", payload={})
    session.commit()
    return True


def revoke_user_sessions(session: Session, user_id: int) -> None:
    """Kill every session of a user (used when an account is deactivated)."""
    session.execute(update(AuthSession).where(AuthSession.user_id == user_id).values(revoked=True))
    session.flush()


def ensure_role(user: User, allowed: set[UserRole]) -> None:
    """Role gate for an already-authenticated user (identity comes from the session)."""
    if user.role not in allowed:
        raise AuthorizationError("نقش شما اجازهٔ این اقدام را ندارد.")


def require_role(session: Session, *, username: str, allowed: set[UserRole]) -> User:
    """Service-level role gate by username (used by domain services, not by HTTP)."""
    user = _find(session, username)
    if user is None or not user.active:
        raise AuthorizationError("کاربر شناخته نشد یا غیرفعال است.")
    ensure_role(user, allowed)
    return user


def set_role(session: Session, *, username: str, role: UserRole, actor: str = "") -> User:
    user = _find(session, username)
    if user is None:
        raise UserError("کاربر یافت نشد.")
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
    user = _find(session, username)
    if user is None:
        raise UserError("کاربر یافت نشد.")
    user.active = active
    session.flush()
    if not active:
        revoke_user_sessions(session, user.id)
    append_entry(
        session,
        action="user.set_active",
        actor=actor,
        payload={"username": username, "active": active},
    )
    return user


__all__ = [
    "AuthenticationError",
    "AuthorizationError",
    "LOCKOUT_DURATION",
    "MAX_FAILED_LOGINS",
    "PBKDF2_ROUNDS",
    "SESSION_TTL",
    "UserError",
    "authenticate",
    "create_user",
    "ensure_role",
    "hash_password",
    "issue_session",
    "list_users",
    "require_role",
    "resolve_session",
    "revoke_session",
    "revoke_user_sessions",
    "set_active",
    "set_role",
    "token_hash",
]
