#!/usr/bin/env python3
"""Reproducible desktop build (Phase 8, ADR-024).

Steps:
  1. Build the React workbench (frontend/dist) with npm.
  2. Run PyInstaller with packaging/aram.spec to produce dist/Aram/.

Run on Windows to produce the Windows package (Aram.exe). The binary is a build
artifact and is never committed (booklet §19). Use --skip-frontend to reuse an
existing frontend/dist, and --skip-pyinstaller to only build the frontend.

Usage:
    python packaging/build_desktop.py
    python packaging/build_desktop.py --skip-frontend
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
SPEC = ROOT / "packaging" / "aram.spec"


def _run(cmd: list[str], cwd: Path) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def build_frontend() -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("npm is required to build the frontend")
    _run([npm, "ci", "--no-audit", "--no-fund"], FRONTEND)
    _run([npm, "run", "build"], FRONTEND)
    if not (FRONTEND / "dist" / "index.html").exists():
        raise SystemExit("frontend build did not produce dist/index.html")


def build_package() -> None:
    pyinstaller = shutil.which("pyinstaller")
    if pyinstaller is None:
        raise SystemExit("pyinstaller is required (pip install pyinstaller)")
    _run([pyinstaller, str(SPEC), "--noconfirm"], ROOT)
    out = ROOT / "dist" / "Aram"
    print(f"Package built: {out}")
    if sys.platform == "win32":
        print(f"Windows executable: {out / 'Aram.exe'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-frontend", action="store_true")
    parser.add_argument("--skip-pyinstaller", action="store_true")
    args = parser.parse_args()
    if not args.skip_frontend:
        build_frontend()
    if not args.skip_pyinstaller:
        build_package()


if __name__ == "__main__":
    main()
