"""Authenticated opt-in DRAFT editor, never normal financial activation."""

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from aram_backend.auth import current_user, require_launch
from aram_backend.database import get_session
from aram_backend.domain.workspace_plan import Change, Note
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    User,
    UserRole,
    WorkspaceHead,
    WorkspaceRevision,
)
from aram_backend.services.note_engine import evaluate_workspace_note
from aram_backend.services.workspace_editing import apply_change
from aram_backend.services.workspace_identity import capture
from aram_backend.services.workspace_preview import (
    WorkspacePreviewError,
    preview_revision,
    retained_graph,
)

router = APIRouter(
    prefix="/api/v1/years/{year_id}/draft", tags=["draft"], dependencies=[Depends(require_launch)]
)


class DraftChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["insert", "move", "delete", "update"]
    note: str = Field(default="new", min_length=1, max_length=36)
    parent: str | None = Field(default=None, max_length=36)
    position: int = Field(default=0, ge=0, le=1000)
    number: str | None = Field(default=None, max_length=32)
    title: str | None = Field(default=None, min_length=1, max_length=512)
    statement: Literal["BS", "IS", "CF", "EQ"] | None = None
    section: str | None = Field(default=None, min_length=1, max_length=64)
    renumber: bool = False

    @model_validator(mode="after")
    def insertion_metadata(self) -> "DraftChange":
        if self.operation == "insert" and not (self.title and self.statement and self.section):
            raise ValueError("عنوان، صورت مالی و بخش برای درج لازم است")
        return self

    def command(self) -> Change:
        values = self.model_dump()
        if self.operation == "insert":
            values["note"] = "new"  # Never reserve or accept a client UUID.
            values["inserted"] = Note(
                "new",
                self.parent,
                self.position,
                self.number or "",
                self.title or "",
                self.statement or "",
                self.section or "",
            )
        return Change(**values)


class CaptureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(gt=0)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    change: DraftChange


class DraftApply(DraftRequest):
    request_key: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")


def _writer(user: User) -> None:
    if user.role not in {UserRole.ADMIN, UserRole.PREPARER}:
        raise HTTPException(403, "ثبت پیش‌نویس فقط برای تهیه‌کننده یا مدیر مجاز است.")


def _engine(session: Session) -> Engine:
    bind = session.get_bind()
    return bind if isinstance(bind, Engine) else bind.engine


def _stored(session: Session, year_id: int, revision: int) -> WorkspaceRevision:
    stored = session.get(WorkspaceRevision, (year_id, revision))
    if stored is None:
        raise HTTPException(404, "نسخهٔ پیش‌نویس در این دوره یافت نشد.")
    if len(stored.document) > 5_000_000:
        raise HTTPException(413, "حجم پیش‌نویس برای ویرایش تعاملی بیش از حد مجاز است.")
    return stored


def _error(exc: ValueError) -> HTTPException:
    return HTTPException(
        409,
        {
            "message_fa": "پیش‌نویس قابل تأیید نیست؛ وابستگی‌ها، نسخه و تغییر منبع را بررسی و دوباره بارگذاری کنید.",
            "reason": str(exc),
            "diagnostics": exc.diagnostics if isinstance(exc, WorkspacePreviewError) else [],
        },
    )


@router.get("")
def read_draft(
    year_id: int,
    revision: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise HTTPException(404, "دوره یافت نشد.")
    head = session.get(WorkspaceHead, year_id)
    if head is None:
        return {
            "exists": False,
            "can_capture": user.role in {UserRole.ADMIN, UserRole.PREPARER}
            and year.status == FiscalYearStatus.DRAFT,
        }
    chosen = revision if revision is not None else head.revision
    stored = _stored(session, year_id, chosen)
    try:
        graph = retained_graph(session, year_id, chosen, stored.digest, current=False)
    except ValueError as exc:
        raise _error(exc) from exc
    history = session.execute(
        select(WorkspaceRevision.revision, WorkspaceRevision.digest)
        .where(WorkspaceRevision.year_id == year_id)
        .order_by(WorkspaceRevision.revision.desc())
        .limit(200)
    ).all()
    return {
        "exists": True,
        "revision": chosen,
        "head": head.revision,
        "digest": stored.digest,
        "graph": asdict(graph),
        "history": [dict(r._mapping) for r in history],
        "can_write": user.role in {UserRole.ADMIN, UserRole.PREPARER}
        and year.status == FiscalYearStatus.DRAFT,
        "mode": "draft",
    }


@router.post("/capture")
def capture_draft(
    year_id: int,
    body: CaptureRequest,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _writer(user)
    try:
        result = capture(_engine(session), year_id)
    except ValueError as exc:
        raise _error(exc) from exc
    return {"revision": result["revision"], "digest": result["digest"]}


@router.post("/preview")
def preview_draft(
    year_id: int,
    body: DraftRequest,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _stored(session, year_id, body.revision)
    try:
        result = preview_revision(
            session, year_id, body.revision, body.digest, body.change.command()
        )
    except ValueError as exc:
        raise _error(exc) from exc
    return asdict(result)


@router.post("/apply")
def apply_draft(
    year_id: int,
    body: DraftApply,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _writer(user)
    _stored(session, year_id, body.revision)
    try:
        result = apply_change(
            _engine(session),
            year_id,
            body.revision,
            body.digest,
            user.username,
            body.request_key,
            body.change.command(),
        )
    except ValueError as exc:
        raise _error(exc) from exc
    return {"revision": result["revision"], "digest": result["digest"]}


@router.get("/evaluate/{note_id}")
def evaluate_draft(
    year_id: int,
    note_id: str,
    revision: int = Query(gt=0),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _stored(session, year_id, revision)
    try:
        return evaluate_workspace_note(session, year_id, revision, note_id)
    except ValueError as exc:
        raise _error(exc) from exc
