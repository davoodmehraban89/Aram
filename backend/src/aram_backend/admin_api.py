"""HTTP API for administration: session auth, users, audit, reopen/lock, backup.

R1 (booklet 2.1): no endpoint accepts an ``actor`` field. Identity comes only from
the server-side session resolved by ``current_user``; the audit log is attributed
to that authenticated username. ``public_router`` holds the three routes that must
work before a session exists (login, desktop launch exchange, first-admin
bootstrap); everything else is behind the single authentication dependency.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.auth import (
    LAUNCH_HEADER,
    bearer_token,
    current_user,
    launch_guard,
    optional_user,
    require_launch,
)
from aram_backend.config import get_settings
from aram_backend.database import get_session
from aram_backend.models import AuditEntry, User, UserRole
from aram_backend.services.audit import verify_chain
from aram_backend.services.backup import (
    BackupError,
    allowed_backup_root,
    confine_dest,
    create_backup,
    restore_backup,
    verify_backup,
)
from aram_backend.services.reopen import (
    ReopenError,
    approve_reopen,
    list_reopen_requests,
    lock_year,
    reopen_year,
    request_reopen,
)
from aram_backend.services.users import (
    AuthenticationError,
    AuthorizationError,
    UserError,
    authenticate,
    create_user,
    ensure_role,
    issue_session,
    list_users,
    revoke_session,
    set_active,
    set_role,
)

# /auth/launch must itself be reachable *before* a grant exists, so it sits on a
# router without the launch dependency; it is protected by the one-time token.
launch_router = APIRouter(prefix="/api/v1", tags=["auth"])
public_router = APIRouter(prefix="/api/v1", tags=["auth"], dependencies=[Depends(require_launch)])
router = APIRouter(
    prefix="/api/v1",
    tags=["admin"],
    dependencies=[Depends(require_launch), Depends(current_user)],
)

_ADMIN = {UserRole.ADMIN}
_REVIEW = {UserRole.ADMIN, UserRole.REVIEWER}


def _require(user: User, allowed: set[UserRole]) -> None:
    try:
        ensure_role(user, allowed)
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _identity(user: User) -> dict:
    return {
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role.value,
    }


# ------------------------------------------------------------------ auth (public)
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@public_router.post("/auth/login")
def login(body: LoginIn, session: Session = Depends(get_session)) -> dict:
    try:
        user = authenticate(session, username=body.username, password=body.password)
    except UserError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    token = issue_session(session, user)
    return {"token": token, "token_type": "Bearer", **_identity(user)}


@router.post("/auth/logout")
def logout(request: Request, session: Session = Depends(get_session)) -> dict:
    """Revoke the presented session. Idempotent; never reveals token validity."""
    revoke_session(session, bearer_token(request))
    return {"logged_out": True}


class LaunchIn(BaseModel):
    token: str = Field(min_length=1, max_length=256)


@launch_router.post("/auth/launch")
def launch_exchange(body: LaunchIn, request: Request) -> dict:
    """Exchange the desktop launcher's one-time token for a launch grant."""
    guard = launch_guard(request)
    if guard is None:
        raise HTTPException(status_code=404, detail="راه‌انداز محلی در این حالت فعال نیست.")
    try:
        grant = guard.exchange(body.token)
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"grant": grant, "header": LAUNCH_HEADER}


@router.get("/auth/me")
def me(user: User = Depends(current_user)) -> dict:
    return _identity(user)


# --------------------------------------------------------------------- users
class UserIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    role: UserRole = UserRole.PREPARER
    display_name: str = Field(default="", max_length=128)


def bootstrap_guard(request: Request, session: Session = Depends(get_session)) -> None:
    """Once any user exists, /users demands a session *before* body validation."""
    if list_users(session):
        current_user(request, session)


@public_router.post("/users", dependencies=[Depends(bootstrap_guard)])
def create_user_endpoint(
    body: UserIn,
    session: Session = Depends(get_session),
    user: User | None = Depends(optional_user),
) -> dict:
    """First-admin bootstrap **only while the database has zero users**.

    Once any user exists this route requires an authenticated ADMIN, exactly like
    the rest of the admin surface. The bootstrap can therefore happen once.
    """
    if list_users(session):
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="ورود لازم است.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        _require(user, _ADMIN)
        role, actor = body.role, user.username
    else:
        role, actor = UserRole.ADMIN, "bootstrap"
    try:
        created = create_user(
            session,
            username=body.username,
            password=body.password,
            role=role,
            display_name=body.display_name,
            actor=actor,
        )
    except UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"username": created.username, "role": created.role.value}


@router.get("/users")
def list_users_endpoint(
    session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict:
    _require(user, _ADMIN)
    return {
        "users": [
            {
                "username": u.username,
                "display_name": u.display_name,
                "role": u.role.value,
                "active": u.active,
            }
            for u in list_users(session)
        ]
    }


class RoleIn(BaseModel):
    role: UserRole


@router.post("/users/{username}/role")
def set_role_endpoint(
    username: str,
    body: RoleIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _require(user, _ADMIN)
    try:
        target = set_role(session, username=username, role=body.role, actor=user.username)
    except UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"username": target.username, "role": target.role.value}


class ActiveIn(BaseModel):
    active: bool


@router.post("/users/{username}/active")
def set_active_endpoint(
    username: str,
    body: ActiveIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _require(user, _ADMIN)
    try:
        target = set_active(session, username=username, active=body.active, actor=user.username)
    except UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"username": target.username, "active": target.active}


# --------------------------------------------------------------------- audit
@router.get("/audit")
def list_audit(year_id: int | None = None, session: Session = Depends(get_session)) -> dict:
    stmt = select(AuditEntry).order_by(AuditEntry.id.asc())
    if year_id is not None:
        stmt = stmt.where(AuditEntry.year_id == year_id)
    entries = session.scalars(stmt).all()
    return {
        "chain_valid": verify_chain(session),
        "entries": [
            {
                "id": e.id,
                "year_id": e.year_id,
                "actor": e.actor,
                "action": e.action,
                "chain_hash": e.chain_hash,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }


@router.get("/audit/verify")
def verify_audit(session: Session = Depends(get_session)) -> dict:
    return {"chain_valid": verify_chain(session)}


# --------------------------------------------------------------- reopen/lock
class ReopenRequestIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


@router.post("/years/{year_id}/reopen/request")
def reopen_request(
    year_id: int,
    body: ReopenRequestIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _require(user, _REVIEW)
    try:
        request = request_reopen(session, year_id, reason=body.reason, requested_by=user.username)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"request_id": request.id, "status": request.status}


@router.post("/reopen/{request_id}/approve")
def reopen_approve(
    request_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict:
    _require(user, _REVIEW)
    try:
        request = approve_reopen(session, request_id, approved_by=user.username)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"request_id": request.id, "status": request.status}


@router.post("/years/{year_id}/reopen")
def reopen(
    year_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict:
    _require(user, _REVIEW)
    try:
        year = reopen_year(session, year_id, actor=user.username)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"year_id": year.id, "status": year.status.value}


@router.post("/years/{year_id}/lock")
def lock(
    year_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict:
    _require(user, _REVIEW)
    try:
        year = lock_year(session, year_id, actor=user.username)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"year_id": year.id, "status": year.status.value}


@router.get("/years/{year_id}/reopen/requests")
def reopen_requests(year_id: int, session: Session = Depends(get_session)) -> dict:
    return {
        "requests": [
            {
                "id": r.id,
                "reason": r.reason,
                "requested_by": r.requested_by,
                "approved_by": r.approved_by,
                "status": r.status,
            }
            for r in list_reopen_requests(session, year_id)
        ]
    }


# -------------------------------------------------------------------- backup
class BackupIn(BaseModel):
    dest: str = Field(min_length=1, max_length=512)


@router.post("/backup")
def backup(
    body: BackupIn, session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict:
    _require(user, _ADMIN)
    settings = get_settings()
    try:
        manifest = create_backup(
            session,
            body.dest,
            store_root=settings.source_store_root,
            backup_root=settings.backup_root,
        )
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"dest": body.dest, "manifest": manifest}


class VerifyBackupIn(BaseModel):
    dest: str = Field(min_length=1, max_length=512)


@router.post("/backup/verify")
def backup_verify(
    body: VerifyBackupIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _require(user, _ADMIN)
    settings = get_settings()
    try:
        return verify_backup(
            body.dest, store_root=settings.source_store_root, backup_root=settings.backup_root
        )
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class RestoreBackupIn(BaseModel):
    dest: str = Field(min_length=1, max_length=512)
    target: str = Field(default="restored", min_length=1, max_length=128)


@router.post("/backup/restore")
def backup_restore(
    body: RestoreBackupIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    """Restore a verified backup, then migrate to head + check triggers (R4).

    The snapshot is restored into a fresh ``target`` subdirectory of the allowed
    data root (never over the live database); the operator then points the app at
    it. ``target`` is confined to the data folder. Admin only.
    """
    _require(user, _ADMIN)
    settings = get_settings()
    root = allowed_backup_root(settings.source_store_root, settings.backup_root)
    try:
        data_dir = confine_dest(body.target, store_root=settings.source_store_root,
                                backup_root=settings.backup_root)
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if data_dir == root:
        raise HTTPException(status_code=422, detail="restore target must be a subdirectory")
    try:
        return restore_backup(
            body.dest,
            data_dir=data_dir,
            store_root=settings.source_store_root,
            backup_root=settings.backup_root,
        )
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
