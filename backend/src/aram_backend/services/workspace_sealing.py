"""Internal opt-in source freeze. Never called implicitly by capture or UI."""

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    WorkspaceHead,
    WorkspaceRevision,
    WorkspaceSeal,
)
from aram_backend.services.workspace_identity import lock_capture, read_source, reconstruct
from aram_backend.workspace_fence import MESSAGE


class WorkspaceSealedError(ValueError):
    pass


def refuse_sealed_source(session: Session, year_id: int) -> None:
    """Before external put, hold writer/sealer exclusion until caller commits.

    PostgreSQL SHARE locks permit concurrent writers, but conflict with the seal
    trigger's generation update. An older RR snapshot fails serialization on
    that row, rather than missing a new seal. SQLite obtains write intent before
    any external effect; busy/snapshot upgrade failure is safely pre-put.
    """
    if session.bind is None:
        raise ValueError("source registration requires a bound session")
    if session.bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT generation FROM workspace_writer_barrier WHERE id = 1 FOR SHARE")
        ).scalar_one()
    elif session.bind.dialect.name == "sqlite":
        generation = session.execute(
            text(
                "UPDATE workspace_writer_barrier SET generation = generation + 1 WHERE id = 1 RETURNING generation"
            )
        ).scalar_one_or_none()
        if generation is None:
            raise WorkspaceSealedError("workspace barrier missing")
    else:
        raise WorkspaceSealedError("unsupported workspace dialect")
    if session.get(WorkspaceSeal, year_id) is not None:
        raise WorkspaceSealedError(MESSAGE)


def seal_legacy_writes(
    engine: Engine, year_id: int, revision: int, digest: str, actor: str
) -> dict[str, object]:
    """Permanent opt-in refusal, NOT normal-app or financial activation.

    Trusted authenticated actor only. No unseal/backfill bypass. Same request
    returns original seal; different revision/digest/actor refuses. Default read
    captures do NOT seal. Legacy builds and status changes also refuse afterward.
    """
    if not actor.strip() or len(actor) > 128:
        raise ValueError("authenticated actor required, at most128 characters")
    with engine.connect() as connection, connection.begin():
        lock_capture(connection)
        with Session(bind=connection) as session:
            prior = session.get(WorkspaceSeal, year_id)
            if prior:
                if (prior.revision, prior.digest, prior.actor) != (revision, digest, actor):
                    raise WorkspaceSealedError("different workspace seal already exists")
                return {"year_id": year_id, "revision": revision, "digest": digest, "actor": actor}
            year = session.get(FiscalYear, year_id)
            if year is None or year.status != FiscalYearStatus.DRAFT:
                raise WorkspaceSealedError("sealing requires a Draft fiscal year")
            head = session.get(WorkspaceHead, year_id)
            if head is None or head.revision != revision:
                raise WorkspaceSealedError("stale workspace head")
            retained = reconstruct(session, year_id, revision)
            if retained["digest"] != digest:
                raise WorkspaceSealedError("workspace digest differs")
            _, _, fingerprint = read_source(session, year_id)
            stored = session.get(WorkspaceRevision, (year_id, revision))
            assert stored is not None
            if stored.source_fingerprint != fingerprint:
                raise WorkspaceSealedError("live source changed before seal")
            session.add(
                WorkspaceSeal(year_id=year_id, revision=revision, digest=digest, actor=actor)
            )
            session.flush()
            return {"year_id": year_id, "revision": revision, "digest": digest, "actor": actor}
