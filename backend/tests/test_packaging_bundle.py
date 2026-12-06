"""Desktop packaging bundle completeness (P8): fonts, migrations, frontend.

The Windows package is a build artifact and is never committed, so what is
testable here is the *recipe*: the PyInstaller spec must include every runtime
data file the packaged app resolves by path. A missing font would let the app open
statements but fail to render a PDF or Word document — a silent feature loss.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SPEC = _REPO / "packaging" / "aram.spec"
_ASSETS = _REPO / "backend" / "src" / "aram_backend" / "assets" / "fonts"


def _spec_text() -> str:
    return _SPEC.read_text(encoding="utf-8")


def test_spec_bundles_the_parseable():
    """The spec stays valid Python (a syntax error would break every build)."""
    ast.parse(_spec_text())


def test_spec_collects_the_bundled_fonts():
    text = _spec_text()
    assert 'collect_data_files("aram_backend", includes=["assets/fonts/*"])' in text
    assert "assets/fonts" in text


def test_spec_bundles_migrations_frontend_and_desktop():
    text = _spec_text()
    assert "migrations" in text  # Alembic upgrade path ships with the app
    assert "frontend_dist" in text  # the React workbench is served at /
    assert "desktop.py" in text  # entry point


def test_font_assets_exist_for_the_bundle_to_collect():
    assert (_ASSETS / "Vazirmatn-Regular.ttf").is_file()
    assert (_ASSETS / "Vazirmatn-Bold.ttf").is_file()
    assert (_ASSETS / "OFL.txt").is_file()
    # a real TrueType file, not a placeholder that would ship broken
    assert (_ASSETS / "Vazirmatn-Regular.ttf").read_bytes()[:4] == b"\x00\x01\x00\x00"


def test_declared_package_data_covers_the_fonts():
    """Even outside PyInstaller, an installed wheel must carry the fonts."""
    pyproject = (_REPO / "backend" / "pyproject.toml").read_text(encoding="utf-8")
    assert "assets/fonts/*.ttf" in pyproject
    assert "assets/fonts/OFL.txt" in pyproject


@pytest.mark.parametrize("script", ["build_desktop.py"])
def test_build_script_is_present_and_runnable_python(script):
    path = _REPO / "packaging" / script
    ast.parse(path.read_text(encoding="utf-8"))


def test_collect_data_files_resolves_the_fonts_into_the_bundle():
    """The exact expression in aram.spec must return the three font assets.

    This is the strongest check available without a Windows/Linux build host: it
    runs PyInstaller's own data-collection hook and asserts the fonts resolve.
    """
    hooks = pytest.importorskip("PyInstaller.utils.hooks")
    collected = hooks.collect_data_files("aram_backend", includes=["assets/fonts/*"])
    names = {Path(src).name for src, _dest in collected}
    assert {"Vazirmatn-Regular.ttf", "Vazirmatn-Bold.ttf", "OFL.txt"} <= names
