"""Tabular persisted-period print semantics and refusal paths."""

from copy import deepcopy
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from aram_backend.models import Company
from aram_backend.services.print_render import (
    PrintRenderError,
    render_pdf,
    render_word,
    statement_print_table,
)
from aram_backend.services.statement_export import collect_export
from test_statement_presentation import _statement, _year

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def _payload(session):
    company = Company(code="table-print", name="Synthetic")
    session.add(company)
    session.flush()
    current = _year(session, company, 1404)
    prior = _year(session, company, 1403)
    _statement(session, current, "0")
    _statement(session, prior, "-2500000")
    return collect_export(session, current.id)


def test_word_uses_rtl_table_repeated_headers_and_source_cells(session):
    payload = _payload(session)
    with ZipFile(BytesIO(render_word(payload))) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    table = root.find(".//w:tbl", NS)
    assert table is not None
    assert table.find("w:tblPr/w:bidiVisual", NS) is not None
    rows = table.findall("w:tr", NS)
    assert len(rows) == 2
    assert rows[0].find("w:trPr/w:tblHeader", NS) is not None
    assert all(r.find("w:trPr/w:cantSplit", NS) is not None for r in rows)
    cells = rows[1].findall("w:tc", NS)
    assert "".join(cells[1].itertext()).startswith("0")
    assert "".join(cells[2].itertext()).startswith("-3")
    assert all(c.find("w:p/w:pPr/w:bidi", NS) is not None for c in cells)


@pytest.mark.parametrize(
    "status,message",
    [
        ("missing_year", "منبع موجود نیست"),
        ("missing_value", "مبلغ موجود نیست"),
        ("ambiguous_identity", "تطبیق هویت مبهم است"),
    ],
)
def test_missing_status_not_numeric_zero(session, status, message):
    payload = _payload(session)
    prior = payload["statements"][0]["lines"][0]["periods"]["comparative"]
    prior.update(status=status, value_rial=None, value_million=None, provenance=None)
    rows = statement_print_table(payload, "BS")
    assert rows[1][1].startswith("0\n")
    assert rows[1][2].startswith(message)
    assert render_pdf(payload).startswith(b"%PDF-")


def test_unmatched_prior_is_printed_with_missing_current(session):
    payload = _payload(session)
    statement = payload["statements"][0]
    prior = statement["lines"][0]["periods"]["comparative"]
    statement["unmatched_comparative_lines"] = [
        {"label": "prior-only", "line_order": 2, "comparative": prior}
    ]
    rows = statement_print_table(payload, "BS")
    assert len(rows) == 3 and "بدون تطبیق قطعی" in rows[2][0]
    assert rows[2][1].startswith("منبع موجود نیست")
    assert rows[2][2].startswith("-3")


@pytest.mark.parametrize("mutation", ["mixed", "year", "unit", "basis"])
def test_invalid_table_contract_refused_by_both_renderers(session, mutation):
    payload = _payload(session)
    row = payload["statements"][0]["lines"][0]
    extra = deepcopy(row)
    if mutation == "mixed":
        extra.pop("periods")
    elif mutation == "year":
        extra["periods"]["current"]["year"] = 1402
    else:
        extra["periods"]["comparative"][mutation] = "unsupported"
    payload["statements"][0]["lines"].append(extra)
    for render in (render_word, render_pdf):
        with pytest.raises(PrintRenderError):
            render(payload)


def test_legacy_payload_has_no_period_table():
    payload = {
        "statements": [{"type": "BS", "lines": [{"label": "legacy", "mapped_total_million": 7}]}]
    }
    assert statement_print_table(payload, "BS") is None
    assert statement_print_table(payload, "IS") is None
    with ZipFile(BytesIO(render_word(payload))) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    assert root.find(".//w:tbl", NS) is None
    assert "legacy: 7" in "".join(root.itertext())
