"""Real period collector -> operational and print exports, not formatter mocks."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from aram_backend.models import Company
from aram_backend.services.print_render import render_pdf, render_word, shape_rtl
from aram_backend.services.statement_export import (
    collect_export,
    export_statements_word_ready,
    export_statements_workbook,
)
from test_statement_presentation import _statement, _year


@pytest.fixture
def years(session):
    company = Company(code="export-periods", name="Synthetic")
    session.add(company)
    session.flush()
    return _year(session, company, 1404), _year(session, company, 1403)


def test_exact_periods_and_source_ids_survive_operational_excel(session, years):
    current, prior = years
    _statement(session, current, "9007199254740993")
    previous = _statement(session, prior, "-2500000")
    wb = load_workbook(BytesIO(export_statements_workbook(session, current.id)))
    sheet = wb["BS"]
    row = dict(zip((c.value for c in sheet[1]), (c.value for c in sheet[2]), strict=True))
    assert row["mapped_total_rial"] == "9007199254740993"
    assert row["comparative_rial"] == "-2500000"
    assert row["comparative_million"] == -3
    assert row["current_year"] == 1404 and row["comparative_year"] == 1403
    assert row["comparative_line_id"] == previous.id
    assert row["comparative_status"] == "available"
    assert row["basis"] == "persisted_statement"
    wb.close()


def test_print_excel_preserves_signed_mr_years_and_basis(session, years):
    current, prior = years
    _statement(session, current, "10000000")
    _statement(session, prior, "-2500000")
    wb = load_workbook(BytesIO(export_statements_word_ready(session, current.id)))
    row = [c.value for c in wb["BS"][5]]
    assert row[1:5] == [10, -3, 1404, 1403]
    assert "بدون ادعای تجدید ارائه" in row[5]
    assert wb["BS"].sheet_view.rightToLeft
    wb.close()


def test_missing_and_unmatched_rows_are_not_current_zeros(session, years):
    current, prior = years
    _statement(session, current, "0")
    _statement(session, prior, "5000000", note="prior-only")
    wb = load_workbook(BytesIO(export_statements_workbook(session, current.id)))
    rows = list(wb["BS"].values)
    assert rows[1][2] == "0" and rows[1][4] is None
    assert rows[1][9] == "missing_note"
    assert rows[2][2] is None and rows[2][4] == "5000000"
    assert "بدون تطبیق قطعی" in rows[2][1]
    wb.close()
    wb = load_workbook(BytesIO(export_statements_word_ready(session, current.id)))
    assert wb["BS"].cell(5, 3).value == "منبع موجود نیست"
    assert wb["BS"].cell(6, 2).value is None
    assert wb["BS"].cell(6, 3).value == 5
    wb.close()


def test_word_and_pdf_receive_same_explicit_period_values(session, years, monkeypatch):
    current, prior = years
    _statement(session, current, "10000000")
    _statement(session, prior, "-2500000")
    payload = collect_export(session, current.id)
    word = render_word(payload)
    with ZipFile(BytesIO(word)) as archive:
        xml = archive.read("word/document.xml").decode()
    from xml.etree import ElementTree as ET

    from fpdf.table import Table

    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    rows = root.findall(".//w:tbl/w:tr", ns)
    header = ["".join(c.itertext()) for c in rows[0].findall("w:tc", ns)]
    assert header == ["شرح", "جاری 1404 (میلیون ریال)", "مقایسه‌ای 1403 (میلیون ریال)"]
    cells = ["".join(c.itertext()) for c in rows[1].findall("w:tc", ns)]
    assert cells[1].startswith("10") and cells[2].startswith("-3")
    assert "بدون ادعای تجدید ارائه" in xml
    assert "صورت" in cells[1] and "ردیف" in cells[2]
    captured = []
    original = Table.row

    def capture(self, cells=(), *args, **kwargs):
        captured.append(list(cells))
        return original(self, cells, *args, **kwargs)

    monkeypatch.setattr(Table, "row", capture)
    pdf = render_pdf(payload)
    assert pdf.startswith(b"%PDF-")
    # Physical PDF order is prior/current/description, so description is rightmost.
    assert captured[0][0] == shape_rtl("مقایسه‌ای 1403 (میلیون ریال)")
    assert captured[1][0].split("\n")[0] == "-3"
    assert captured[1][1].split("\n")[0] == "10"


@pytest.mark.parametrize(
    "status,value,text",
    [
        ("available", 0, "0"),
        ("missing_value", None, "مبلغ موجود نیست"),
        ("missing_year", None, "منبع موجود نیست"),
        ("ambiguous_identity", None, "تطبیق هویت مبهم است"),
    ],
)
def test_print_status_preserves_absence_and_zero(status, value, text):
    from aram_backend.services.statement_presentation import period_display

    assert period_display({"status": status, "value_million": value}) == text


def test_multiperiod_pdf_paginates_with_bundled_font_without_network(session, years, monkeypatch):
    import socket

    current, prior = years
    _statement(session, current, "10000000")
    _statement(session, prior, "-2500000")
    payload = collect_export(session, current.id)
    row = payload["statements"][0]["lines"][0]
    payload["statements"][0]["lines"] = [
        {**row, "label": f"عنوان طولانی فارسی آزمایشی {i}"} for i in range(160)
    ]

    def forbidden(*args, **kwargs):
        raise AssertionError("Print attempted a network connection")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    pdf = render_pdf(payload)
    assert pdf.count(b"/Type /Page") > 2
    assert b"/FontFile2" in pdf
    with ZipFile(BytesIO(render_word(payload))) as archive:
        xml = archive.read("word/document.xml").decode()
    from xml.etree import ElementTree as ET

    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    rows = root.findall(".//w:tbl/w:tr", ns)
    assert len(rows) == 161
    assert all("".join(row.findall("w:tc", ns)[2].itertext()).startswith("-3") for row in rows[1:])


def test_actual_build_api_and_export_agree_on_different_periods(session):
    from aram_backend.services.statement_build import build_statements
    from aram_backend.statement_api import list_statements
    from test_multi_period import _seed_year

    company = Company(code="built-export", name="Synthetic")
    session.add(company)
    session.flush()
    current = _seed_year(session, company, 1404, "111101", 10, "10")
    prior = _seed_year(session, company, 1403, "111101", 7, "10")
    build_statements(session, prior.id, statement_types=("BS",))
    build_statements(session, current.id, statement_types=("BS",))
    api = list_statements(current.id, session)["statements"]
    assert api == collect_export(session, current.id)["statements"]
    wb = load_workbook(BytesIO(export_statements_workbook(session, current.id)))
    assert wb["BS"].cell(2, 3).value == "10000000"
    assert wb["BS"].cell(2, 5).value == "7000000"
    wb.close()
