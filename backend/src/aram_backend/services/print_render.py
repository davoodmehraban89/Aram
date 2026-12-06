"""Offline RTL print renderer (booklet 3.1 §3 Q8 / D1-01; bundled Vazirmatn).

Renders the governed print document — the four statements, evaluated notes, and a
table of contents — to an offline Word (.docx) file with right-to-left paragraphs
and the bundled Vazirmatn font (SIL OFL 1.1, shipped in ``assets/fonts``). The
document structure (numbering, cross-references, TOC) comes from the pure-domain
``print_document`` mechanism (ADR-044); this module is the renderer that consumes
the resolved structure plus the audited export payload. No network access; the
font is bundled so rendering works fully offline. Every figure is the exact
integer-rial mapped total with a million-rial display column (ADR-012/039).
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from aram_backend.domain.print_document import (
    DocSection,
    PrintDocument,
    build_print_document,
)

FONT_NAME = "Vazirmatn"
_ASSETS = Path(__file__).resolve().parent.parent / "assets" / "fonts"


class PrintRenderError(ValueError):
    """Raised when a print document cannot be rendered safely."""


def regular_font_path() -> Path:
    """Absolute path to the bundled Vazirmatn Regular TTF (offline)."""
    return _ASSETS / "Vazirmatn-Regular.ttf"


def bold_font_path() -> Path:
    return _ASSETS / "Vazirmatn-Bold.ttf"


def bundled_font_available() -> bool:
    return regular_font_path().is_file() and bold_font_path().is_file()


def build_document_from_payload(payload: dict[str, Any]) -> PrintDocument:
    """Derive the print-document structure (statements + notes) from the export.

    Statements come first (kind statement), then notes (kind note), each numbered
    by its official note number when present. The TOC is built in document order.
    """
    sections: list[DocSection] = []
    for st in payload.get("statements", []):
        sections.append(
            DocSection(
                key=f"stmt_{st['type']}",
                kind="statement",
                title=str(st.get("label_fa", st["type"])),
                number=str(st["type"]),
            )
        )
    for note in payload.get("notes", []):
        number = str(note.get("note_number", "")).strip()
        if not number:
            continue
        sections.append(
            DocSection(
                key=f"note_{number}",
                kind="note",
                title=f"یادداشت {number}",
                number=number,
            )
        )
    if not sections:
        raise PrintRenderError("export payload has no statements or notes to render")
    return build_print_document(tuple(sections))


def _set_rtl(paragraph: Any) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    p_pr.append(bidi)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _style_run(run: Any, *, bold: bool = False, size: int = 11) -> None:
    run.font.name = FONT_NAME
    run.font.size = Pt(size)
    run.font.bold = bold
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        r_fonts.set(qn(attr), FONT_NAME)


def _add_par(doc: Any, text: str, *, bold: bool = False, size: int = 11) -> Any:
    p = doc.add_paragraph()
    _set_rtl(p)
    run = p.add_run(text)
    _style_run(run, bold=bold, size=size)
    return p


def render_word(payload: dict[str, Any], document: PrintDocument | None = None) -> bytes:
    """Render the export payload to an offline RTL Word document (bytes)."""
    if not bundled_font_available():
        raise PrintRenderError("bundled Vazirmatn font is missing")
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = Pt(11)

    company = str(payload.get("company", ""))
    year = payload.get("year", "")
    _add_par(doc, f"صورت‌های مالی {company} — سال {year}", bold=True, size=16)
    _add_par(doc, f"وضعیت: {payload.get('status', '')}")

    resolved = document if document is not None else build_document_from_payload(payload)

    _add_par(doc, "فهرست مطالب", bold=True, size=13)
    for entry in resolved.toc:
        _add_par(doc, f"{entry.number}. {entry.title}")

    stmt_by_type = {st["type"]: st for st in payload.get("statements", [])}
    note_by_number = {str(n.get("note_number", "")): n for n in payload.get("notes", [])}
    for section in resolved.sections:
        _add_par(doc, f"{section.number}. {section.title}", bold=True, size=13)
        if section.kind == "statement":
            st = stmt_by_type.get(section.number)
            if st is not None:
                for line in st.get("lines", []):
                    million = line.get("mapped_total_million")
                    label = str(line.get("label", ""))
                    text = f"{label}: {million:,}" if million is not None else f"{label}:"
                    _add_par(doc, text)
        elif section.kind == "note":
            note = note_by_number.get(section.number)
            if note is not None:
                for row in note.get("rows", []):
                    label = str(row.get("label", ""))
                    value = row.get("value")
                    text = f"{label}: {value}" if value is not None else label
                    _add_par(doc, text)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


__all__ = [
    "FONT_NAME",
    "PrintRenderError",
    "bold_font_path",
    "build_document_from_payload",
    "bundled_font_available",
    "regular_font_path",
    "render_word",
]
