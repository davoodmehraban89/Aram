"""Offline Windows desktop entrypoint (Phase 8, booklet §15).

Runs the FastAPI backend and serves the bundled React workbench on 127.0.0.1
(loopback only; zero runtime network). On first launch it initializes a local
SQLite database (WAL, foreign keys ON) and the content-addressed source store in
a per-user data directory, applying the schema and D-07 immutability triggers.

The packaged executable (PyInstaller, see packaging/aram.spec) bundles this
module, the migrations, and the built frontend (frontend/dist). No external
service, browser plugin, or network access is required at runtime.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from aram_backend import __version__
from aram_backend.admin_api import launch_router
from aram_backend.admin_api import public_router as auth_router
from aram_backend.admin_api import router as admin_router
from aram_backend.auth import LaunchGuard
from aram_backend.config import get_settings
from aram_backend.database import build_engine, ensure_triggers
from aram_backend.models import FiscalYearStatus, StatementType  # noqa: F401 (register mappers)
from aram_backend.schemas import HealthResponse
from aram_backend.services.schema import require_triggers, upgrade_to_head
from aram_backend.statement_api import router as statement_router


def default_data_dir() -> Path:
    """Per-user data directory (override with ARAM_DATA_DIR)."""
    override = os.environ.get("ARAM_DATA_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "Aram"
    return Path.home() / ".aram"


def _bundled_frontend() -> Path | None:
    """Locate the built React workbench (PyInstaller _MEIPASS or repo dist)."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "frontend_dist")
    candidates.append(Path(__file__).resolve().parents[2] / "frontend_dist")
    candidates.append(Path(__file__).resolve().parents[3] / "frontend" / "dist")
    for candidate in candidates:
        if (candidate / "index.html").exists():
            return candidate
    return None


def initialize_database(data_dir: Path) -> None:
    """Bring the local database to the current schema via Alembic (R4).

    Replaces the old ``Base.metadata.create_all`` production path: an existing
    install is *migrated* on update (``alembic upgrade head``) rather than left
    on a stale schema. Fresh, versioned, and legacy ``create_all`` databases all
    converge to head (ADR-035). The D-07 trigger set is re-installed and then
    verified before the app serves — a missing trigger is a hard failure.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "source_store").mkdir(exist_ok=True)
    db_url = f"sqlite:///{data_dir / 'aram.db'}"
    upgrade_to_head(db_url)
    engine = build_engine(db_url)
    try:
        ensure_triggers(engine)
        require_triggers(engine)
    finally:
        engine.dispose()


def create_desktop_app() -> FastAPI:
    """Desktop app guarded by a one-time local launch token (R1, booklet 2.1).

    The launcher arms a random 256-bit token and hands it to the browser it opens
    in the URL *fragment* (never sent over HTTP, never logged). The page exchanges
    it once at /auth/launch for a grant kept in sessionStorage; every later call
    carries that grant in X-Aram-Launch. Another process on the same machine has
    neither the token nor the grant, so it cannot drive the API — not even the
    first-admin bootstrap.
    """
    app = FastAPI(
        title="Aram Desktop", version=__version__, docs_url=None, redoc_url=None, openapi_url=None
    )
    guard = LaunchGuard()
    app.state.launch_guard = guard
    app.state.launch_token = guard.arm()
    app.include_router(launch_router)
    app.include_router(auth_router)
    app.include_router(statement_router)
    app.include_router(admin_router)

    @app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="Aram Desktop", version=__version__)

    frontend = _bundled_frontend()
    if frontend is not None:
        app.mount("/", StaticFiles(directory=str(frontend), html=True), name="workbench")
    return app


def _open_browser_when_ready(port: int, launch_token: str, timeout: float = 30.0) -> None:
    """Open the workbench once the loopback port answers, token in the fragment."""
    import socket
    import threading
    import time
    import webbrowser

    def _wait_and_open() -> None:
        deadline = time.monotonic() + timeout
        url = f"http://127.0.0.1:{port}/#launch={launch_token}"
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    webbrowser.open(url)
                    return
            except OSError:
                time.sleep(0.2)

    threading.Thread(target=_wait_and_open, daemon=True).start()


def main() -> None:
    import uvicorn

    from aram_backend.database import reconfigure

    trial = "--demo" in sys.argv
    data_dir = default_data_dir()
    if trial and not os.environ.get("ARAM_DATA_DIR"):
        data_dir = data_dir.with_name("AramTrial")
    initialize_database(data_dir)
    if trial:
        from sqlalchemy.orm import Session

        from aram_backend.services.desktop_demo import seed_demo
        bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
        engine = build_engine(f"sqlite:///{data_dir / 'aram.db'}")
        try:
            with Session(engine) as session:
                seed_demo(session, bundle / "packs" / "demo" / "desktop_trial.json", data_dir / "source_store")
                session.commit()
        finally:
            engine.dispose()
    # Point the shared settings + engine at the local data dir before serving.
    db_url = f"sqlite:///{data_dir / 'aram.db'}"
    os.environ["ARAM_DATABASE_URL"] = db_url
    os.environ["ARAM_SOURCE_STORE_ROOT"] = str(data_dir / "source_store")
    get_settings.cache_clear()
    reconfigure(db_url)

    app = create_desktop_app()
    port = int(os.environ.get("ARAM_PORT", "8765"))
    _open_browser_when_ready(port, app.state.launch_token)
    # Loopback only: the desktop app never exposes a network interface.
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
