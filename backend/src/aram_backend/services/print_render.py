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

import arabic_reshaper
from bidi.algorithm import get_display
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from fpdf import FPDF

from aram_backend.domain.print_document import (
    DocSection,
    PrintDocument,
    build_print_document,
)
from aram_backend.services.statement_presentation import (
    period_display,
    period_reference,
    presentation_rows,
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


def _section_rows(
    payload: dict[str, Any], section_key: str, kind: str
) -> list[tuple[str, str | None]]:
    """Rows for one section: (label, value_text or None) — never a fake zero."""
    if kind == "statement":
        st = next((s for s in payload.get("statements", []) if str(s["type"]) == section_key), None)
        if st is None:
            return []
        rows: list[tuple[str, str | None]] = []
        for line in presentation_rows(st):
            million = line.get("mapped_total_million")
            label = str(line.get("label", ""))
            periods = line.get("periods")
            if periods:
                current, prior = periods["current"], periods["comparative"]
                value = (
                    f"جاری {current['year']}: {period_display(current)}؛ "
                    f"مقایسه‌ای {prior['year']}: {period_display(prior)} "
                    "(میلیون ریال؛ صورت ساخته‌شده، بدون ادعای تجدید ارائه) "
                    f"منشأ جاری: {period_reference(current)}؛ منشأ مقایسه‌ای: {period_reference(prior)}"
                )
                rows.append((label, value))
            else:
                rows.append((label, f"{million:,}" if million is not None else None))
        return rows
    note = next(
        (n for n in payload.get("notes", []) if str(n.get("note_number", "")) == section_key),
        None,
    )
    if note is None:
        return []
    return [
        (str(row.get("label", "")), None if row.get("value") is None else str(row.get("value")))
        for row in note.get("rows", [])
    ]


def statement_print_table(payload: dict[str, Any], key: str) -> list[list[str]] | None:
    """Logical RTL columns; cells use shared amounts, not paragraph parsing."""
    statement = next((st for st in payload.get("statements", []) if st["type"] == key), None)
    rows = presentation_rows(statement) if statement is not None else []
    if not rows or not any(row.get("periods") for row in rows):
        return None
    if not all(row.get("periods") for row in rows):
        raise PrintRenderError("mixed period and legacy statement rows")
    first = rows[0]["periods"]
    years = (first["current"]["year"], first["comparative"]["year"])
    table = [["شرح", f"جاری {years[0]} (میلیون ریال)", f"مقایسه‌ای {years[1]} (میلیون ریال)"]]
    for row in rows:
        current, prior = row["periods"]["current"], row["periods"]["comparative"]
        if (current["year"], prior["year"]) != years:
            raise PrintRenderError("inconsistent period years in statement table")
        if any(
            period.get("basis") != "persisted_statement" or period.get("unit") != "rial"
            for period in (current, prior)
        ):
            raise PrintRenderError("unsupported period basis or unit in statement table")
        table.append(
            [
                str(row.get("label", "")),
                f"{period_display(current)}\n{period_reference(current)}",
                f"{period_display(prior)}\n{period_reference(prior)}",
            ]
        )
    return table


def _word_statement_table(doc: Any, rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    table._tbl.tblPr.append(OxmlElement("w:bidiVisual"))
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for index, values in enumerate(rows):
        row = table.rows[0] if index == 0 else table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell, value in zip(row.cells, values, strict=True):
            paragraph = cell.paragraphs[0]
            _set_rtl(paragraph)
            _style_run(paragraph.add_run(value), bold=index == 0, size=10)


def shape_rtl(text: str) -> str:
    """Join Arabic/Persian letter forms and apply the bidi algorithm.

    The PDF writer has no text-shaping engine of its own, so a right-to-left run
    must be presented in visual order before it reaches the page: ``reshape``
    connects the contextual letter forms and ``get_display`` resolves the bidi
    levels. Digits and Latin runs are left in place.
    """
    return str(get_display(arabic_reshaper.reshape(text)))


def render_pdf(payload: dict[str, Any], document: PrintDocument | None = None) -> bytes:
    """Render the export payload to an offline RTL PDF (bundled Vazirmatn, TOC).

    Same content contract as the Word renderer (ADR-044 structure: TOC, numbered
    sections, statements then notes), every figure in million rial. Text is shaped
    (contextual letter forms + bidi) and drawn right-aligned; the bundled font is
    embedded in the file, so it renders identically on a machine that has never
    seen Vazirmatn installed. Long labels wrap at the printable width.
    """
    if not bundled_font_available():
        raise PrintRenderError("bundled Vazirmatn font is missing")
    resolved = document if document is not None else build_document_from_payload(payload)

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.add_font(FONT_NAME, "", str(regular_font_path()))
    pdf.add_font(FONT_NAME, "B", str(bold_font_path()))
    pdf.add_page()
    pdf.set_margins(15, 15, 15)
    right = pdf.w - pdf.r_margin
    body_width = pdf.epw
    bottom = pdf.h - 15
    state = {"y": 15.0}

    def new_page() -> None:
        pdf.add_page()
        state["y"] = 15.0

    def line(text: str, *, bold: bool = False, size: int = 11) -> None:
        """Draw one shaped, right-aligned line, wrapping at the printable width."""
        pdf.set_font(FONT_NAME, "B" if bold else "", size=size)
        step = size * 0.55
        words = shape_rtl(text).split(" ")
        current: list[str] = []
        for word in words:
            candidate = " ".join([*current, word])
            if current and pdf.get_string_width(candidate) > body_width:
                state["y"] += step
                if state["y"] > bottom:
                    new_page()
                pdf.text(
                    right - pdf.get_string_width(" ".join(current)), state["y"], " ".join(current)
                )
                current = [word]
            else:
                current.append(word)
        state["y"] += step
        if state["y"] > bottom:
            new_page()
        pdf.text(right - pdf.get_string_width(" ".join(current)), state["y"], " ".join(current))

    company = str(payload.get("company", ""))
    year = payload.get("year", "")
    line(f"صورت‌های مالی {company} — سال {year}", bold=True, size=16)
    state["y"] += 2
    line(f"وضعیت: {payload.get('status', '')}")

    line("فهرست مطالب", bold=True, size=13)
    for entry in resolved.toc:
        line(f"{entry.number}. {entry.title}")

    for section in resolved.sections:
        state["y"] += 3
        if state["y"] > bottom:
            new_page()
        line(f"{section.number}. {section.title}", bold=True, size=13)
        cells = (
            statement_print_table(payload, section.number) if section.kind == "statement" else None
        )
        if cells:
            line("مبنای ارقام: صورت ساخته‌شده؛ بدون ادعای تجدید ارائه", size=10)
            pdf.set_font(FONT_NAME, size=9)
            pdf.set_xy(pdf.l_margin, state["y"] + 3)
            # FPDF table coordinates are physically LTR: put description on the right.
            shaped = [
                ["\n".join(shape_rtl(part) for part in cell.split("\n")) for cell in reversed(row)]
                for row in cells
            ]
            with pdf.table(
                rows=shaped,
                col_widths=(45, 45, 90),
                text_align="RIGHT",
                line_height=5,
                padding=2,
                repeat_headings=1,
            ):
                pass
            state["y"] = pdf.get_y() + 2
        else:
            for label, value in _section_rows(payload, section.number, section.kind):
                line(f"{label}: {value}" if value is not None else label)

    return bytes(pdf.output())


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

    for section in resolved.sections:
        _add_par(doc, f"{section.number}. {section.title}", bold=True, size=13)
        cells = (
            statement_print_table(payload, section.number) if section.kind == "statement" else None
        )
        if cells:
            _add_par(doc, "مبنای ارقام: صورت ساخته‌شده؛ بدون ادعای تجدید ارائه", size=10)
            _word_statement_table(doc, cells)
        else:
            for label, value in _section_rows(payload, section.number, section.kind):
                text = f"{label}: {value}" if value is not None else f"{label}:"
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
    "render_pdf",
    "render_word",
    "shape_rtl",
]
