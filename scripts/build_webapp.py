#!/usr/bin/env python3
"""Assemble the browser edition into docs/ for GitHub Pages.

Copies the UI shell (webapp/) plus the exact, unmodified engine modules from
backend/src/aram_backend/ so the deployed app runs the same tested code.

Usage: python scripts/build_webapp.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "src" / "aram_backend"
WEB = ROOT / "webapp"
OUT = ROOT / "docs"

ENGINE_FILES = [
    "__init__.py",
    "pilot_workbook.py",
    "pilot_engine.py",
    "pilot_editing.py",
    "pilot_demo.py",
    "pilot_store.py",
]
UI_FILES = ["index.html", "styles.css", "app.js", "bridge.py"]


def main() -> None:
    pkg = OUT / "py" / "aram_backend"
    pkg.mkdir(parents=True, exist_ok=True)
    for name in ENGINE_FILES:
        shutil.copyfile(SRC / name, pkg / name)
    for name in UI_FILES:
        shutil.copyfile(WEB / name, OUT / name)
    vendor = OUT / "vendor"
    vendor.mkdir(parents=True, exist_ok=True)
    for whl in sorted((WEB / "vendor").glob("*.whl")):
        shutil.copyfile(whl, vendor / whl.name)
    # GitHub Pages: skip Jekyll so every file is served verbatim.
    (OUT / ".nojekyll").write_text("")
    print("Built browser edition into docs/:")
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(ROOT)}  ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
