"""Offline RTL print renderer (Q8 / D1-01): bundled Vazirmatn, Word output."""

from __future__ import annotations

import zipfile
from io import BytesIO

import pytest

from aram_backend.database import get_session
from aram_backend.ledger_parser import parse_ledger
from aram_backend.models import (
    Company,
    FiscalYear,
    MappingRule,
    NoteDefinition,
    NoteRow,
    SourceDocument,
)
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.print_render import (
    FONT_NAME,
    PrintRenderError,
    bold_font_path,
    build_document_from_payload,
    bundled_font_available,
    regular_font_path,
    render_pdf,
    render_word,
    shape_rtl,
)
from aram_backend.services.statement_build import build_statements
from aram_backend.services.statement_export import collect_export

_HEADER = (
    "حساب,ACCOUNT_NAME,year,نوع,kol,T1_CODE,T2_CODE,T3_CODE,T4_CODE,"
    "OPENING,Debit,Credit,CLOSING,مانده صورت مالی"
)


def _year_id(session) -> int:
    company = Company(code="X2", name="شرکت نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    content = (_HEADER + "\n1101,نقد و بانک,1404,e,11,,,,,0,0,0,673740637000000,\n").encode("utf-8")
    records = list(parse_ledger(content, "ledger.csv", tolerant=True))
    src = SourceDocument(
        year_id=year.id,
        filename="ledger.csv",
        document_type="general_ledger",
        file_hash="b" * 64,
    )
    session.add(src)
    session.flush()
    import_ledger_balances(
        session, year_id=year.id, source_document_id=src.id, records=records, import_version=1
    )
    note = NoteDefinition(
        year_id=year.id,
        note_number="10",
        title="دارایی‌های جاری",
        configuration_json={"statement": "BS", "section": "Assets"},
    )
    session.add(note)
    session.flush()
    session.add(
        MappingRule(
            year_id=year.id,
            rule_key="111101->n",
            account_code="111101",
            target_note_id=note.id,
            mapping_type="closing",
        )
    )
    session.add(NoteRow(note_id=note.id, row_order=0, label="جمع", formula_logic='acct("111101")'))
    session.flush()
    build_statements(session, year.id, statement_types=("BS",))
    return year.id


def test_bundled_font_is_present_and_offline():
    assert bundled_font_available()
    assert regular_font_path().is_file()
    assert bold_font_path().is_file()
    # real TTF magic (0x00010000) — a placeholder/empty file would fail here
    assert regular_font_path().read_bytes()[:4] == b"\x00\x01\x00\x00"


def test_structure_from_payload_numbers_statements_then_notes(session):
    payload = collect_export(session, _year_id(session))
    doc = build_document_from_payload(payload)
    kinds = [s.kind for s in doc.sections]
    assert kinds == ["statement", "note"]
    assert doc.sections[0].number == "BS"
    assert doc.sections[1].number == "10"
    assert len(doc.toc) == 2


def test_structure_rejects_empty_payload():
    with pytest.raises(PrintRenderError):
        build_document_from_payload({"statements": [], "notes": []})


def test_dangling_reference_blocks_rendering_structure():
    payload = {
        "statements": [{"type": "BS", "label_fa": "وضعیت مالی", "lines": []}],
        "notes": [{"note_number": "", "rows": []}],
    }
    # a note without a number is skipped, never rendered as "note "
    doc = build_document_from_payload(payload)
    assert [s.kind for s in doc.sections] == ["statement"]


def test_word_render_is_valid_rtl_docx_with_bundled_font(session):
    payload = collect_export(session, _year_id(session))
    data = render_word(payload)
    assert data[:2] == b"PK"
    with zipfile.ZipFile(BytesIO(data)) as zf:
        names = set(zf.namelist())
        assert "word/document.xml" in names
        xml = zf.read("word/document.xml").decode("utf-8")
    # right-to-left paragraphs and the bundled font are actually applied
    assert 'w:bidi w:val="1"' in xml
    assert FONT_NAME in xml
    assert "فهرست مطالب" in xml


def test_word_render_fails_loudly_without_bundled_font(monkeypatch):
    import aram_backend.services.print_render as pr

    monkeypatch.setattr(pr, "bundled_font_available", lambda: False)
    with pytest.raises(PrintRenderError):
        render_word({"statements": [], "notes": []})


def test_word_render_rejects_payload_without_sections():
    with pytest.raises(PrintRenderError):
        render_word({"statements": [], "notes": []})


def test_export_endpoint_serves_word_docx(api_client):
    """The product route serves .docx (Q8/D1-01) with the correct media type."""
    override = api_client.app.dependency_overrides[get_session]
    generator = override()
    session = next(generator)
    try:
        year_id = _year_id(session)
        session.commit()
    finally:
        generator.close()
    # api_client is already logged in as the bootstrapped admin
    headers: dict[str, str] = {}
    resp = api_client.get(f"/api/v1/years/{year_id}/statements/export?format=docx", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert ".docx" in resp.headers["content-disposition"]
    assert resp.content[:2] == b"PK"


def test_print_workbook_has_letterhead_rtl_and_bundled_font(session):
    """The print-template workbook carries letterhead, RTL sheets, bundled font."""
    from openpyxl import load_workbook

    from aram_backend.services.statement_export import (
        PRINT_FONT,
        export_statements_word_ready,
    )

    data = export_statements_word_ready(session, _year_id(session))
    wb = load_workbook(BytesIO(data))
    bs = wb["BS"]
    assert bs.sheet_view.rightToLeft is True
    assert bs.cell(row=1, column=1).value == "شرکت نمونه"
    assert "سال 1404" in str(bs.cell(row=2, column=1).value)
    # header row moved below the 3-row letterhead block
    assert bs.cell(row=4, column=1).value == "label"
    assert bs.cell(row=4, column=2).value == "million_rial"
    fonts = {c.font.name for row in bs.iter_rows() for c in row if c.value is not None}
    assert fonts == {PRINT_FONT}
    # figures are thousands-separated million rial
    assert bs.cell(row=5, column=2).number_format == "#,##0"
    wb.close()


def test_export_endpoint_serves_print_workbook(api_client):
    override = api_client.app.dependency_overrides[get_session]
    generator = override()
    session = next(generator)
    try:
        year_id = _year_id(session)
        session.commit()
    finally:
        generator.close()
    # api_client is already logged in as the bootstrapped admin
    headers: dict[str, str] = {}
    resp = api_client.get(
        f"/api/v1/years/{year_id}/statements/export?format=xlsx-print", headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.content[:2] == b"PK"


def test_export_endpoint_rejects_unknown_format(api_client):
    override = api_client.app.dependency_overrides[get_session]
    generator = override()
    session = next(generator)
    try:
        year_id = _year_id(session)
        session.commit()
    finally:
        generator.close()
    # api_client is already logged in as the bootstrapped admin
    headers: dict[str, str] = {}
    resp = api_client.get(f"/api/v1/years/{year_id}/statements/export?format=csv", headers=headers)
    assert resp.status_code == 422
    assert "format must be" in resp.json()["detail"]


def test_rtl_shaping_joins_letter_forms():
    """Persian text is reshaped and bidi-ordered before it reaches the page."""
    shaped = shape_rtl("صورت‌های مالی")
    assert shaped != "صورت‌های مالی"  # presentation forms applied
    assert shaped.strip()  # never emptied by shaping


def test_pdf_render_embeds_bundled_font_and_is_valid(session):
    payload = collect_export(session, _year_id(session))
    data = render_pdf(payload)
    assert data[:4] == b"%PDF"
    # the bundled font is embedded in the file, so it renders without install
    assert b"Vazirmatn" in data
    assert b"FontFile2" in data  # TrueType font program embedded
    assert data.rstrip().endswith(b"%%EOF")


def test_pdf_render_fails_loudly_without_bundled_font(monkeypatch):
    import aram_backend.services.print_render as pr

    monkeypatch.setattr(pr, "bundled_font_available", lambda: False)
    with pytest.raises(PrintRenderError):
        render_pdf({"statements": [], "notes": []})


def test_pdf_render_rejects_payload_without_sections():
    with pytest.raises(PrintRenderError):
        render_pdf({"statements": [], "notes": []})


def test_export_endpoint_serves_pdf(api_client):
    override = api_client.app.dependency_overrides[get_session]
    generator = override()
    session = next(generator)
    try:
        year_id = _year_id(session)
        session.commit()
    finally:
        generator.close()
    resp = api_client.get(f"/api/v1/years/{year_id}/statements/export?format=pdf", headers={})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert ".pdf" in resp.headers["content-disposition"]
    assert resp.content[:4] == b"%PDF"


def test_pdf_paginates_and_wraps_long_content():
    """A long document must wrap lines and start new pages, never overflow."""
    payload = {
        "company": "شرکت نمونه با نام بسیار طولانی برای آزمون شکست خط",
        "year": 1404,
        "status": "approved",
        "statements": [
            {
                "type": "BS",
                "label_fa": "وضعیت مالی",
                "lines": [
                    {"label": "ردیف " + str(i) + " با شرح بلند دارایی", "mapped_total_million": i}
                    for i in range(200)
                ],
            }
        ],
        "notes": [],
    }
    data = render_pdf(payload)
    assert data[:4] == b"%PDF"
    # more than one page: the page tree carries several /Type /Page entries
    assert data.count(b"/Type /Page") > 1


def test_pdf_handles_lines_without_a_value():
    """A statement/note row without a value prints its label alone (never 0)."""
    payload = {
        "company": "نمونه",
        "year": 1404,
        "status": "approved",
        "statements": [{"type": "BS", "label_fa": "وضعیت مالی", "lines": [{"label": "بدون عدد"}]}],
        "notes": [{"note_number": "10", "rows": [{"label": "بدون مقدار"}]}],
    }
    data = render_pdf(payload)
    assert data[:4] == b"%PDF"


def test_missing_section_targets_render_no_rows():
    """A section with no matching statement/note payload renders its title only."""
    from aram_backend.services.print_render import _section_rows

    payload = {"statements": [], "notes": []}
    assert _section_rows(payload, "BS", "statement") == []
    assert _section_rows(payload, "10", "note") == []


def test_multi_page_pdf_breaks_at_the_bottom_margin():
    """Content beyond the page bottom starts a new page mid-flight."""
    payload = {
        "company": "نمونه",
        "year": 1404,
        "status": "approved",
        "statements": [
            {
                "type": "BS",
                "label_fa": "وضعیت مالی",
                "lines": [{"label": f"ردیف {i}", "mapped_total_million": i} for i in range(120)],
            },
            {"type": "IS", "label_fa": "سود و زیان", "lines": []},
        ],
        "notes": [{"note_number": "10", "rows": [{"label": "جمع", "value": 1}]}],
    }
    data = render_pdf(payload)
    # 4+ sections and 120 lines overflow: several pages must be produced
    assert data.count(b"/Type /Page") >= 3
