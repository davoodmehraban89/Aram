# Aram desktop packaging (Phase 8)

Offline Windows desktop app: FastAPI backend + bundled React workbench on
`127.0.0.1` only, local SQLite + content-addressed source store, zero runtime
network. See `docs/adr/ADR-024-desktop-packaging.md`.

## Build (reproducible)

On Windows (for the Windows package):

```bat
python packaging\build_desktop.py
```

This builds `frontend/dist` (npm ci + build) and runs PyInstaller with
`packaging/aram.spec`, producing `dist\Aram\Aram.exe`.

Options:

```bat
python packaging\build_desktop.py --skip-frontend      :: reuse existing frontend/dist
python packaging\build_desktop.py --skip-pyinstaller   :: only build the frontend
```

The bundle carries `backend/src/aram_backend/assets/fonts/*.ttf` (bundled Vazirmatn,
OFL 1.1) so the packaged app can render the RTL PDF and Word outputs offline —
see `collect_data_files("aram_backend", includes=["assets/fonts/*"])` in
`aram.spec`. A missing font is a hard failure at render time (`PrintRenderError`),
never a silent fallback to a system font.

Manual PyInstaller (after the frontend is built):

```bat
pip install pyinstaller
pyinstaller packaging\aram.spec --noconfirm
```

## Run

```bat
dist\Aram\Aram.exe
```

Then open `http://127.0.0.1:8765/`. Data lives under `%APPDATA%\Aram`
(override with `ARAM_DATA_DIR`; port with `ARAM_PORT`).

## Notes

- The executable/ZIP is a **build artifact** and is never committed (booklet §19).
  CI/release builds it from this recipe; the spec + build script are the reviewable
  source of truth.
- Loopback-only binding; no network interface is exposed.
- First launch creates the schema + immutability triggers idempotently.
