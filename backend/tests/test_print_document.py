"""Print-document structure: auto numbering, cross-references, TOC (B1-12; ADR-044)."""

from __future__ import annotations

import pytest

from aram_backend.domain.print_document import (
    DocSection,
    PrintDocumentError,
    build_print_document,
    parse_sections,
)


def _sections():
    return (
        DocSection(key="BS", kind="statement", title="ترازنامه"),
        DocSection(key="IS", kind="statement", title="صورت سود و زیان"),
        DocSection(key="note-5", kind="note", title="درآمد عملیاتی", number="5"),
        DocSection(key="note-6", kind="note", title="بهای تمام شده"),
        DocSection(key="note-7", kind="note", title="هزینه‌های اداری", refs=("note-5", "note-6")),
    )


class TestParse:
    def test_valid(self):
        sections = parse_sections(
            [
                {"key": "BS", "kind": "statement", "title": "ترازنامه"},
                {"key": "note-5", "kind": "note", "title": "درآمد", "number": "5", "refs": ["BS"]},
            ]
        )
        assert len(sections) == 2
        assert sections[1].number == "5"
        assert sections[1].refs == ("BS",)

    def test_bad_kind_rejected(self):
        with pytest.raises(PrintDocumentError, match="kind"):
            parse_sections([{"key": "x", "kind": "chart", "title": "t"}])

    def test_missing_title_rejected(self):
        with pytest.raises(PrintDocumentError, match="title"):
            parse_sections([{"key": "x", "kind": "note", "title": ""}])

    def test_missing_key_rejected(self):
        with pytest.raises(PrintDocumentError, match="key"):
            parse_sections([{"key": "", "kind": "note", "title": "t"}])

    def test_refs_non_list_rejected(self):
        with pytest.raises(PrintDocumentError, match="refs"):
            parse_sections([{"key": "x", "kind": "note", "title": "t", "refs": "BS"}])

    def test_non_list_rejected(self):
        with pytest.raises(PrintDocumentError, match="list"):
            parse_sections({})


class TestNumbering:
    def test_auto_number_per_kind(self):
        doc = build_print_document(_sections())
        by_key = {s.key: s for s in doc.sections}
        assert by_key["BS"].number == "1"
        assert by_key["IS"].number == "2"
        # note-5 explicit "5"; note-6 auto "1"; note-7 auto "2".
        assert by_key["note-5"].number == "5"
        assert by_key["note-6"].number == "1"
        assert by_key["note-7"].number == "2"

    def test_explicit_number_wins(self):
        sections = (
            DocSection(key="n1", kind="note", title="a", number="12"),
            DocSection(key="n2", kind="note", title="b"),
        )
        doc = build_print_document(sections)
        by_key = {s.key: s for s in doc.sections}
        assert by_key["n1"].number == "12"
        assert by_key["n2"].number == "1"

    def test_duplicate_key_rejected(self):
        sections = (
            DocSection(key="x", kind="note", title="a"),
            DocSection(key="x", kind="note", title="b"),
        )
        with pytest.raises(PrintDocumentError, match="duplicate section key"):
            build_print_document(sections)

    def test_duplicate_number_within_kind_rejected(self):
        sections = (
            DocSection(key="a", kind="note", title="a", number="5"),
            DocSection(key="b", kind="note", title="b", number="5"),
        )
        with pytest.raises(PrintDocumentError, match="duplicate number"):
            build_print_document(sections)

    def test_same_number_different_kind_ok(self):
        sections = (
            DocSection(key="s", kind="statement", title="s", number="1"),
            DocSection(key="n", kind="note", title="n", number="1"),
        )
        doc = build_print_document(sections)
        assert len(doc.sections) == 2

    def test_empty_document_rejected(self):
        with pytest.raises(PrintDocumentError, match="at least one"):
            build_print_document(())


class TestCrossReferences:
    def test_refs_resolve_to_numbers(self):
        doc = build_print_document(_sections())
        by_key = {s.key: s for s in doc.sections}
        # note-7 refs note-5 (number 5) and note-6 (number 1).
        assert by_key["note-7"].ref_numbers == ("5", "1")

    def test_dangling_ref_blocks(self):
        sections = (DocSection(key="a", kind="note", title="a", refs=("missing",)),)
        with pytest.raises(PrintDocumentError, match="no target"):
            build_print_document(sections)

    def test_ref_to_statement(self):
        sections = (
            DocSection(key="BS", kind="statement", title="ترازنامه"),
            DocSection(key="n", kind="note", title="n", refs=("BS",)),
        )
        doc = build_print_document(sections)
        by_key = {s.key: s for s in doc.sections}
        assert by_key["n"].ref_numbers == ("1",)


class TestToc:
    def test_toc_in_order(self):
        doc = build_print_document(_sections())
        assert [e.key for e in doc.toc] == ["BS", "IS", "note-5", "note-6", "note-7"]
        assert doc.toc[0].number == "1"
        assert doc.toc[0].title == "ترازنامه"

    def test_toc_matches_sections(self):
        doc = build_print_document(_sections())
        assert len(doc.toc) == len(doc.sections)
        for entry, section in zip(doc.toc, doc.sections, strict=True):
            assert entry.number == section.number
            assert entry.title == section.title
