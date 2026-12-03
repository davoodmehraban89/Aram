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
from aram_backend.admin_api import router as admin_router
from aram_backend.config import get_settings
from aram_backend.database import Base, build_engine, ensure_triggers
from aram_backend.models import FiscalYearStatus, StatementType  # noqa: F401 (register mappers)
from aram_backend.schemas import HealthResponse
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
    """Create the schema + triggers idempotently for a fresh local install."""
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "source_store").mkdir(exist_ok=True)
    db_path = data_dir / "aram.db"
    engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    engine.dispose()


def create_desktop_app() -> FastAPI:
    app = FastAPI(title="Aram Desktop", version=__version__)
    app.include_router(statement_router)
    app.include_router(admin_router)

    @app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="Aram Desktop", version=__version__)

    frontend = _bundled_frontend()
    if frontend is not None:
        app.mount("/", StaticFiles(directory=str(frontend), html=True), name="workbench")
    return app


def main() -> None:
    import uvicorn

    from aram_backend.database import reconfigure

    data_dir = default_data_dir()
    initialize_database(data_dir)
    # Point the shared settings + engine at the local data dir before serving.
    db_url = f"sqlite:///{data_dir / 'aram.db'}"
    os.environ["ARAM_DATABASE_URL"] = db_url
    os.environ["ARAM_SOURCE_STORE_ROOT"] = str(data_dir / "source_store")
    get_settings.cache_clear()
    reconfigure(db_url)

    app = create_desktop_app()
    # Loopback only: the desktop app never exposes a network interface.
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("ARAM_PORT", "8765")), log_level="info")


if __name__ == "__main__":
    main()
