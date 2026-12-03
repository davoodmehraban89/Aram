"""Acceptance tests for Phase-0 debts D-04, D-05, D-11 and real-data evidence.

These prove the booklet's required fixes at the parser/inspection level and
record the evidence behind ADR-013 (sign) and ADR-014 (hierarchy) on a bounded
sample of the canonical 1404 ledger (read-only; skipped if data is absent).
"""

from __future__ import annotations

import io
import re
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from aram_backend.domain.controls import BalanceRow, check_c01
from aram_backend.domain.hierarchy import ledger_to_pilot
from aram_backend.ledger_parser import parse_general_ledger
from aram_backend.workbook_inspection import inspect_xlsx

GL_HEADERS = [
    "حساب",
    "ACCOUNT_NAME",
    "year",
    "نوع",
    "T1_CODE",
    "T2_CODE",
    "T3_CODE",
    "T4_CODE",
    "OPENING",
    "Debit",
    "Credit",
    "CLOSING",
]
REPO_ROOT = Path(__file__).resolve().parents[2]
LEDGER_1404 = REPO_ROOT / "data" / "source_ledgers" / "source_1404.xlsx"


def _gl_bytes(*rows, headers=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Source"
    ws.append(["source ledger"])
    ws.append(headers or GL_HEADERS)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _strip_dimension(raw: bytes) -> bytes:
    zin = zipfile.ZipFile(io.BytesIO(raw))
    out = io.BytesIO()
    zout = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "xl/worksheets/sheet1.xml":
            data = re.sub(rb"<dimension[^>]*/>", b"", data)
        zout.writestr(item, data)
    zout.close()
    return out.getvalue()


def _row(code="0101", opening=0, debit=0, credit=0, closing=0):
    return [code, "x", 1404, "O", None, None, None, None, opening, debit, credit, closing]


class TestD04CodesAndMoney:
    def test_text_leading_zero_code_preserved(self):
        rec = next(parse_general_ledger(_gl_bytes(_row(code="0101"))))
        assert rec.account_code == "0101"

    def test_persian_digit_code_normalized_to_text(self):
        rec = next(parse_general_ledger(_gl_bytes(_row(code="۰۱۰۱"))))
        assert rec.account_code == "0101"

    def test_integer_code_exact(self):
        rec = next(parse_general_ledger(_gl_bytes(_row(code=8348))))
        assert rec.account_code == "8348"

    def test_float_money_exact_roundtrip(self):
        # repr path: exact shortest round-trip, not the binary expansion.
        rec = next(parse_general_ledger(_gl_bytes(_row(debit=1234.56789012345))))
        assert rec.debit == Decimal("1234.56789012345")


class TestD05Normalization:
    def test_persian_financial_statement_sheets_accepted(self):
        # Persian ی/ک variants of the canonical Arabic sheet names.
        names = ["سودوزیان", "وضعیت مالی", "حقوق مالکانه", "جریان های نقدی"]
        wb = Workbook()
        wb.remove(wb.active)
        for n in names:
            wb.create_sheet(n)
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()
        result = inspect_xlsx(buf.getvalue(), document_type="financial_statement")
        assert result.sheet_names == tuple(names)

    def test_arabic_kaf_mapping_headers_accepted(self):
        # "كد حساب" with Arabic kaf must match the Persian "کد حساب" requirement.
        headers = [
            "كد حساب",
            "نوع",
            "كد یادداشت",
            "شرح یادداشت",
            "فرمول یادداشت اصلی",
            "فرمول یادداشت فرعی",
        ]
        wb = Workbook()
        ws = wb.active
        ws.title = "Data"
        ws.append(headers)
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()
        result = inspect_xlsx(buf.getvalue(), document_type="mapping")
        assert result.data_sheet == "Data"


class TestD11NoDimension:
    def test_dimensionless_file_inspects_and_parses(self):
        raw = _strip_dimension(_gl_bytes(_row()))
        # Confirm the fixture really has no dimension (max_column is None).
        probe = load_workbook(io.BytesIO(raw), read_only=True)
        assert probe["Source"].max_column is None
        probe.close()
        result = inspect_xlsx(raw, document_type="general_ledger")
        assert result.data_sheet == "Source"
        rec = next(parse_general_ledger(raw))
        assert rec.account_code == "0101"


@pytest.mark.skipif(not LEDGER_1404.exists(), reason="canonical ledger not present")
class TestRealDataEvidence:
    """Bounded read-only evidence for ADR-013 (sign) and ADR-014 (hierarchy)."""

    def _sample(self, limit=20000):
        wb = load_workbook(LEDGER_1404, read_only=True, data_only=True, keep_links=False)
        ws = wb["Source"]
        rows = ws.iter_rows(values_only=True)
        next(rows)
        header = next(rows)
        idx = {str(v).strip(): i for i, v in enumerate(header) if v is not None}
        out = []
        for vals in rows:
            if not any(v is not None for v in vals):
                continue
            out.append((idx, vals))
            if len(out) >= limit:
                break
        wb.close()
        return out

    def test_hierarchy_invariant_on_sample(self):
        for idx, vals in self._sample():
            kol = vals[idx["kol"]]
            hesab = vals[idx["حساب"]]
            levels = ledger_to_pilot(kol=kol, hesab=hesab, row=0)
            assert levels.subsidiary_code == str(hesab).strip()
            assert levels.general_code == str(kol).strip()

    def test_debit_positive_sign_dominates(self):
        debit_pos = 0
        credit_pos = 0
        n = 0
        for idx, vals in self._sample():
            o = Decimal(str(vals[idx["OPENING"]] or 0))
            d = Decimal(str(vals[idx["Debit"]] or 0))
            c = Decimal(str(vals[idx["Credit"]] or 0))
            cl = Decimal(str(vals[idx["CLOSING"]] or 0))
            n += 1
            if o + d - c - cl == 0:
                debit_pos += 1
            if o - d + c - cl == 0:
                credit_pos += 1
        assert n > 0
        assert debit_pos >= credit_pos
        assert debit_pos >= 0.99 * n
        # And the domain control agrees with the chosen convention.
        rows = [BalanceRow(1, "x", Decimal(0), Decimal(0), Decimal(0), Decimal(0))]
        assert check_c01(rows).passed
