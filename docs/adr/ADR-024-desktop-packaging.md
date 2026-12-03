# ADR-024 — Offline desktop packaging (Phase 8)

- Status: Accepted (Phase 8)
- Date: 2026-12-03
- Booklet: §15 Phase 8 (reproducible Windows package), §19 (no committed binaries)

## Context

The product must run as an offline Windows desktop/local application: the React
workbench and the FastAPI backend together, on loopback only, with a local SQLite
database and content-addressed source store, and zero runtime network. The package
must be reproducible from source and reviewable; binaries are build artifacts, not
committed source (booklet §19).

## Decision

### Desktop entrypoint (`aram_backend/desktop.py`)

- `default_data_dir()`: per-user data directory (`%APPDATA%/Aram` on Windows,
  `~/.aram` elsewhere; override `ARAM_DATA_DIR`).
- `initialize_database()`: idempotent `create_all` + D-07 triggers on a local
  SQLite file (WAL-capable, foreign keys ON via the shared engine), and creates the
  source-store directory.
- `create_desktop_app()`: FastAPI with the statement + admin routers, a health
  endpoint, and the bundled React workbench mounted at `/` (StaticFiles html).
- `main()`: initialize the DB, rebind the shared engine to the local file
  (`database.reconfigure`), and run uvicorn on **127.0.0.1** only (port `ARAM_PORT`,
  default 8765). No network interface is exposed.

### Reproducible build (`packaging/`)

- `build_desktop.py`: builds `frontend/dist` (npm ci + build), then runs PyInstaller.
- `aram.spec`: one-folder PyInstaller package `dist/Aram/` (`Aram.exe` on Windows)
  bundling the backend, the built frontend as `frontend_dist`, migrations, and
  required data/hidden imports (sqlalchemy sqlite dialect, uvicorn, openpyxl,
  multipart). `console=True` keeps logs visible for review.
- The Windows package is built on Windows from this recipe; CI/release produces the
  artifact. **No EXE/ZIP/binary is committed** (§19).

## Consequences

- A clean Windows machine runs `Aram.exe` with no Python, Node, or network needed;
  all data stays local under the per-user data dir.
- The build is reproducible from source (pinned frontend lockfile + spec).
- Loopback-only binding satisfies the zero-runtime-network constraint.
- Schema is created idempotently on first launch; migrations are bundled for
  upgrade paths.

## Rejected alternatives

- One-file EXE: slower startup and trickier data-file resolution for FastAPI/uvicorn;
  one-folder is more reliable and inspectable.
- Bundling a separate web server or requiring an installed Python/Node: violates the
  clean-environment, offline goal.
- Committing the built EXE/ZIP: prohibited by §19 (large binaries); the recipe is the
  reviewable source of truth.
- Binding 0.0.0.0: would expose a network interface; the desktop app is loopback-only.
