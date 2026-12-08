# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Aram offline desktop app (Phase 8, ADR-024).

Build (from the repo root, after `python packaging/build_desktop.py` prepares
frontend/dist):

    pyinstaller packaging/aram.spec --noconfirm

Produces a one-folder Windows package `dist/Aram/` whose `Aram.exe` runs the
FastAPI backend + bundled React workbench on 127.0.0.1 only. No runtime network.
The binary is a build artifact and is NOT committed (booklet §19); CI/release
builds it from this reproducible recipe.
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
BACKEND_SRC = ROOT / "backend" / "src"
FRONTEND_DIST = ROOT / "frontend" / "dist"


# Bundle the built React workbench as frontend_dist (served at / by desktop.py).
datas = [(str(ROOT / "packs" / "demo"), "packs/demo"),
         (str(ROOT / "packs" / "reference-audit-1405"), "packs/reference-audit-1405")]
if FRONTEND_DIST.exists():
    datas.append((str(FRONTEND_DIST), "frontend_dist"))
# Bundle Alembic migrations + config for upgrade paths.
migrations = ROOT / "backend" / "migrations"
if migrations.exists():
    datas.append((str(migrations), "migrations"))
alembic_ini = ROOT / "backend" / "alembic.ini"
if alembic_ini.exists():
    datas.append((str(alembic_ini), "."))
# Bundled print font (Q8/D1-01): the PDF/Word renderers resolve
# aram_backend/assets/fonts at runtime, so the TTFs must ship inside the bundle.
# Without this the desktop build can open statements but cannot render a PDF or a
# Word document — a silent feature loss in the packaged app.
datas += collect_data_files("aram_backend", includes=["assets/fonts/*"])
# openpyxl / sqlalchemy / uvicorn data files.
datas += collect_data_files("openpyxl")
datas += collect_data_files("uvicorn")

hiddenimports = []
hiddenimports += collect_submodules("aram_backend")
hiddenimports += collect_submodules("sqlalchemy")
hiddenimports += collect_submodules("uvicorn")
hiddenimports += [
    "sqlalchemy.dialects.sqlite",
    "sqlite3",
    "multipart",
    "python_multipart",
]

a = Analysis(
    [str(BACKEND_SRC / "aram_backend" / "desktop.py")],
    pathex=[str(BACKEND_SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "hypothesis", "mypy", "ruff"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Aram",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,  # keep logs visible for review; flip to False for a windowed build
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Aram",
)
