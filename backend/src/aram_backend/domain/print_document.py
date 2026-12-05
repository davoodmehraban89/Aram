"""Print-document structure: auto numbering, cross-references, TOC (B1-12; ADR-044).

The complete print document assembles the four statements, notes 1–29, and
narrative blocks into one governed document. This module is the *structural*
mechanism — it assigns section numbers, resolves cross-references to those
numbers, and builds the table of contents. It is pure domain and general: the
section list, titles, and any explicit numbers are pack data (no company constant
in source). The renderer (offline PDF/Word/Excel RTL, bundled Vazirmatn) consumes
the resolved structure in a later phase.

Numbering: an explicit ``number`` (from the pack / official layout) wins; a
section without one is auto-numbered sequentially within its kind. A
cross-reference must resolve to an existing section — a dangling reference is a
structural error (never silently dropped), because a printed "see note X" that
points nowhere is a defect. ``#REF!``-style missing targets block, consistent with
§8 rule 13 (missing is not zero).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SECTION_KINDS = frozenset({"statement", "note", "narrative"})


class PrintDocumentError(ValueError):
    """Raised when the document structure is invalid (never coerced)."""


@dataclass(frozen=True)
class DocSection:
    """One document block: a statement, a note, or a narrative."""

    key: str
    kind: str
    title: str
    number: str | None = None
    refs: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResolvedSection:
    """A section with its final number and resolved cross-reference numbers."""

    key: str
    kind: str
    title: str
    number: str
    ref_numbers: tuple[str, ...] = ()


@dataclass(frozen=True)
class TocEntry:
    number: str
    title: str
    key: str


@dataclass(frozen=True)
class PrintDocument:
    sections: tuple[ResolvedSection, ...] = field(default_factory=tuple)
    toc: tuple[TocEntry, ...] = field(default_factory=tuple)


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise PrintDocumentError(msg)


def parse_sections(raw: list[Any]) -> tuple[DocSection, ...]:
    """Validate a list of section dicts into DocSection tuples."""
    _require(isinstance(raw, list), "sections must be a list")
    out: list[DocSection] = []
    for item in raw:
        _require(isinstance(item, dict), "section must be an object")
        key = str(item.get("key", "")).strip()
        _require(bool(key), "section: key required")
        kind = str(item.get("kind", "")).strip()
        _require(
            kind in SECTION_KINDS, f"section {key}: kind {kind!r} not in {sorted(SECTION_KINDS)}"
        )
        title = str(item.get("title", "")).strip()
        _require(bool(title), f"section {key}: title required")
        number = item.get("number")
        if number is not None:
            number = str(number).strip()
            _require(bool(number), f"section {key}: number must be non-empty when given")
        refs_raw = item.get("refs", [])
        _require(isinstance(refs_raw, list), f"section {key}: refs must be a list")
        refs = tuple(str(r).strip() for r in refs_raw)
        _require(all(refs), f"section {key}: refs must be non-empty keys")
        out.append(DocSection(key=key, kind=kind, title=title, number=number, refs=refs))
    return tuple(out)


def build_print_document(sections: tuple[DocSection, ...]) -> PrintDocument:
    """Assign numbers, resolve cross-references, and build the TOC.

    Explicit numbers win; sections without one are auto-numbered sequentially
    within their kind (statement 1.., note 1.., narrative 1..). Every cross-
    reference must target an existing section; a dangling reference raises
    ``PrintDocumentError``. Duplicate keys or duplicate final numbers within a
    kind are structural errors.
    """
    _require(bool(sections), "document must have at least one section")
    keys = [s.key for s in sections]
    _require(len(keys) == len(set(keys)), "duplicate section key")
    by_key = {s.key: s for s in sections}

    # Assign final numbers: explicit wins, else auto-increment per kind.
    counters: dict[str, int] = {}
    numbers: dict[str, str] = {}
    for section in sections:
        if section.number is not None:
            numbers[section.key] = section.number
        else:
            counters[section.kind] = counters.get(section.kind, 0) + 1
            numbers[section.key] = str(counters[section.kind])

    # Final numbers must be unique within a kind (no two notes both "5").
    seen: set[tuple[str, str]] = set()
    for section in sections:
        pair = (section.kind, numbers[section.key])
        _require(
            pair not in seen, f"duplicate number {numbers[section.key]!r} for kind {section.kind}"
        )
        seen.add(pair)

    # Resolve cross-references to target numbers; dangling refs block.
    resolved: list[ResolvedSection] = []
    for section in sections:
        ref_numbers: list[str] = []
        for ref in section.refs:
            target = by_key.get(ref)
            if target is None:
                raise PrintDocumentError(
                    f"section {section.key}: cross-reference {ref!r} has no target "
                    "(missing, not zero)"
                )
            ref_numbers.append(numbers[target.key])
        resolved.append(
            ResolvedSection(
                key=section.key,
                kind=section.kind,
                title=section.title,
                number=numbers[section.key],
                ref_numbers=tuple(ref_numbers),
            )
        )

    toc = tuple(TocEntry(number=s.number, title=s.title, key=s.key) for s in resolved)
    return PrintDocument(sections=tuple(resolved), toc=toc)


__all__ = [
    "PrintDocumentError",
    "DocSection",
    "ResolvedSection",
    "TocEntry",
    "PrintDocument",
    "parse_sections",
    "build_print_document",
    "SECTION_KINDS",
]
