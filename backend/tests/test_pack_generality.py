"""Product-generality guard (booklet 2 ب‌1 / booklet 3 B1-01, ADR-038).

Two invariants:
1. No company name, account code, or heading is hardcoded in product source
   (``backend/src``, ``frontend/src``). They live only in packs/ and the DB.
2. The engine is data-driven: a *second* company is built from a pack alone,
   with zero code changes (the synthetic ``demo-co`` pack proves this).
"""

from __future__ import annotations

import json
from pathlib import Path

from aram_backend.domain.pack import load_pack, parse_pack

_REPO = Path(__file__).resolve().parents[2]
_FIXTURE = Path(__file__).parent / "fixtures" / "forbidden_company_terms.json"
_PRODUCT_DIRS = (_REPO / "backend" / "src", _REPO / "frontend" / "src")
_SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx"}


def _forbidden_terms() -> list[str]:
    data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return list(data["company_fragments"]) + list(data["account_codes"])


def _product_files() -> list[Path]:
    files: list[Path] = []
    for root in _PRODUCT_DIRS:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if p.is_file() and p.suffix in _SOURCE_SUFFIXES:
                files.append(p)
    return files


def test_no_company_strings_in_product_source():
    terms = _forbidden_terms()
    offenders: list[str] = []
    for p in _product_files():
        text = p.read_text(encoding="utf-8", errors="replace")
        for term in terms:
            if term in text:
                offenders.append(f"{p.relative_to(_REPO)}: {term!r}")
    assert not offenders, "company-specific strings found in product source:\n" + "\n".join(
        offenders
    )


def test_product_source_scanned():
    # Guard against the scan silently finding nothing (e.g. wrong path).
    assert len(_product_files()) > 10


def test_second_company_builds_from_pack_only():
    """A different company is fully described by a pack, no code change."""
    demo = load_pack(_REPO / "packs" / "demo-co" / "pack.json")
    other = parse_pack(
        {
            "pack_id": "other-co",
            "version": "2.0.0",
            "company_label": "A Completely Different Entity",
            "statements": [
                {
                    "statement": "IS",
                    "title": "Income",
                    "rows": [
                        {"order": 0, "label": "Sales", "note": {"internal": "1", "printed": "1"}},
                        {"order": 1, "label": "Net", "is_total": True, "sums": ["1"]},
                    ],
                }
            ],
            "notes": [{"printed": "1", "title": "Sales", "kind": "K1", "source": "L"}],
            "internal_to_printed": {"1": "1"},
        }
    )
    # Same code path, different data → different company, statements, note map.
    assert demo.company_label != other.company_label
    assert demo.pack_id != other.pack_id
    assert {s.statement for s in demo.statements} != {s.statement for s in other.statements}
    assert demo.internal_to_printed != other.internal_to_printed
    # The demo pack itself carries no real-company identifier.
    demo_text = (_REPO / "packs" / "demo-co" / "pack.json").read_text(encoding="utf-8")
    for term in json.loads(_FIXTURE.read_text(encoding="utf-8"))["company_fragments"]:
        assert term not in demo_text
