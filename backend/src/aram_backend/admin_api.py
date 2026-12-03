"""HTTP API for Phase 7 administration: users, audit, reopen/lock, backup.

Sensitive actions are gated by local role (``require_role``) and attributed to a
username in the hash-chained audit log. Offline desktop: no runtime network.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.config import get_settings
from aram_backend.database import get_session
from aram_backend.models import AuditEntry, UserRole
from aram_backend.services.audit import verify_chain
from aram_backend.services.backup import BackupError, create_backup, verify_backup
from aram_backend.services.reopen import (
    ReopenError,
    approve_reopen,
    list_reopen_requests,
    lock_year,
    reopen_year,
    request_reopen,
)
from aram_backend.services.users import (
    AuthorizationError,
    UserError,
    authenticate,
    create_user,
    list_users,
    require_role,
    set_active,
    set_role,
)

router = APIRouter(prefix="/api/v1", tags=["admin"])

_ADMIN = {UserRole.ADMIN}
_REVIEW = {UserRole.ADMIN, UserRole.REVIEWER}


def _guard(session: Session, actor: str, allowed: set[UserRole]) -> None:
    try:
        require_role(session, username=actor, allowed=allowed)
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


# --------------------------------------------------------------------- users
class UserIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    role: UserRole = UserRole.PREPARER
    display_name: str = Field(default="", max_length=128)
    actor: str = Field(default="", max_length=64)


@router.post("/users")
def create_user_endpoint(body: UserIn, session: Session = Depends(get_session)) -> dict:
    # Bootstrap: the very first user is created without an existing admin and is
    # forced to the admin role (offline desktop install). Afterwards, only an
    # admin may create users.
    bootstrap = not list_users(session)
    if not bootstrap:
        _guard(session, body.actor, _ADMIN)
    role = UserRole.ADMIN if bootstrap else body.role
    try:
        user = create_user(
            session,
            username=body.username,
            password=body.password,
            role=role,
            display_name=body.display_name,
            actor=body.actor,
        )
    except UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"username": user.username, "role": user.role.value}


@router.get("/users")
def list_users_endpoint(actor: str = "", session: Session = Depends(get_session)) -> dict:
    _guard(session, actor, _ADMIN)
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


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@router.post("/auth/login")
def login(body: LoginIn, session: Session = Depends(get_session)) -> dict:
    try:
        user = authenticate(session, username=body.username, password=body.password)
    except UserError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"username": user.username, "display_name": user.display_name, "role": user.role.value}


class RoleIn(BaseModel):
    role: UserRole
    actor: str = Field(default="", max_length=64)


@router.post("/users/{username}/role")
def set_role_endpoint(username: str, body: RoleIn, session: Session = Depends(get_session)) -> dict:
    _guard(session, body.actor, _ADMIN)
    try:
        user = set_role(session, username=username, role=body.role, actor=body.actor)
    except UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"username": user.username, "role": user.role.value}


class ActiveIn(BaseModel):
    active: bool
    actor: str = Field(default="", max_length=64)


@router.post("/users/{username}/active")
def set_active_endpoint(
    username: str, body: ActiveIn, session: Session = Depends(get_session)
) -> dict:
    _guard(session, body.actor, _ADMIN)
    try:
        user = set_active(session, username=username, active=body.active, actor=body.actor)
    except UserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"username": user.username, "active": user.active}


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
    actor: str = Field(default="", max_length=64)


@router.post("/years/{year_id}/reopen/request")
def reopen_request(
    year_id: int, body: ReopenRequestIn, session: Session = Depends(get_session)
) -> dict:
    _guard(session, body.actor, _REVIEW)
    try:
        request = request_reopen(session, year_id, reason=body.reason, requested_by=body.actor)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"request_id": request.id, "status": request.status}


class ActorIn(BaseModel):
    actor: str = Field(default="", max_length=64)


@router.post("/reopen/{request_id}/approve")
def reopen_approve(request_id: int, body: ActorIn, session: Session = Depends(get_session)) -> dict:
    _guard(session, body.actor, _REVIEW)
    try:
        request = approve_reopen(session, request_id, approved_by=body.actor)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"request_id": request.id, "status": request.status}


@router.post("/years/{year_id}/reopen")
def reopen(year_id: int, body: ActorIn, session: Session = Depends(get_session)) -> dict:
    _guard(session, body.actor, _REVIEW)
    try:
        year = reopen_year(session, year_id, actor=body.actor)
    except ReopenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"year_id": year.id, "status": year.status.value}


@router.post("/years/{year_id}/lock")
def lock(year_id: int, body: ActorIn, session: Session = Depends(get_session)) -> dict:
    _guard(session, body.actor, _REVIEW)
    try:
        year = lock_year(session, year_id, actor=body.actor)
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
    actor: str = Field(default="", max_length=64)


@router.post("/backup")
def backup(body: BackupIn, session: Session = Depends(get_session)) -> dict:
    _guard(session, body.actor, _ADMIN)
    try:
        manifest = create_backup(session, body.dest, store_root=get_settings().source_store_root)
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"dest": body.dest, "manifest": manifest}


class VerifyBackupIn(BaseModel):
    dest: str = Field(min_length=1, max_length=512)
    actor: str = Field(default="", max_length=64)


@router.post("/backup/verify")
def backup_verify(body: VerifyBackupIn, session: Session = Depends(get_session)) -> dict:
    _guard(session, body.actor, _ADMIN)
    try:
        return verify_backup(body.dest)
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
