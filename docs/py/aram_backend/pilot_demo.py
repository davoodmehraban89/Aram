"""Synthetic demo workbook for the Pilot workbench.

Every value here is fabricated for demonstration and is clearly labelled as
such in the company name, the workbook itself, the API and the UI. It never
touches canonical data and must never be used for real financial reporting.
The trial balance is balanced; two suspense accounts are intentionally left
unmapped so the exception-queue workflow can be exercised end to end.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO

from openpyxl import Workbook

from aram_backend.pilot_workbook import SHEET_HEADERS

DEMO_COMPANY_CODE = "DEMO"
DEMO_COMPANY_NAME = "شرکت ساختگی دمو (دادهٔ کاملاً غیرواقعی)"
DEMO_YEAR = 1404
DEMO_REVIEWER = "بازبین دمو (ساختگی)"
DEMO_REVIEW_DATE = "2026-12-03"

# (full_code, name, general_code, general_name, subsidiary_code,
#  closing, debit, credit, statement, section, note_number, approval)
_DEMO_ACCOUNTS = [
    ("1001", "نقد و بانک", "10", "دارایی‌های جاری", "01", 12_500_000_000, 7_500_000_000, 5_000_000_000, "BS", "Assets", "01", "Approved"),
    ("1002", "دریافتنی‌های تجاری", "10", "دارایی‌های جاری", "02", 8_300_000_000, 6_100_000_000, 4_300_000_000, "BS", "Assets", "02", "Approved"),
    ("1003", "موجودی کالا", "10", "دارایی‌های جاری", "03", 15_200_000_000, 9_400_000_000, 7_100_000_000, "BS", "Assets", "03", "Approved"),
    ("1004", "پیش‌پرداخت‌ها", "10", "دارایی‌های جاری", "04", 1_100_000_000, 800_000_000, 500_000_000, "BS", "Assets", "04", "Draft"),
    ("1101", "دارایی‌های ثابت مشهود", "11", "دارایی‌های غیرجاری", "01", 22_000_000_000, 4_000_000_000, 0, "BS", "Assets", "05", "Approved"),
    ("1102", "استهلاک انباشته", "11", "دارایی‌های غیرجاری", "02", -3_600_000_000, 0, 900_000_000, "BS", "Assets", "05", "Approved"),
    ("2001", "پرداختنی‌های تجاری", "20", "بدهی‌های جاری", "01", -6_400_000_000, 3_200_000_000, 4_100_000_000, "BS", "Liabilities", "06", "Approved"),
    ("2003", "ذخیره مالیات", "20", "بدهی‌های جاری", "03", -1_900_000_000, 0, 1_900_000_000, "BS", "Liabilities", "08", "Approved"),
    ("2101", "تسهیلات مالی", "21", "بدهی‌های غیرجاری", "01", -14_000_000_000, 2_000_000_000, 5_000_000_000, "BS", "Liabilities", "07", "Approved"),
    ("3001", "سرمایه", "30", "حقوق مالکانه", "01", -20_000_000_000, 0, 0, "BS", "Equity", "09", "Approved"),
    ("3002", "سود انباشته", "30", "حقوق مالکانه", "02", -13_000_000_000, 0, 0, "BS", "Equity", "10", "Approved"),
    ("4001", "فروش", "40", "درآمدها", "01", -18_700_000_000, 0, 18_700_000_000, "IS", "Revenue", "11", "Approved"),
    ("4002", "سایر درآمدها", "40", "درآمدها", "02", -400_000_000, 0, 400_000_000, "IS", "Revenue", "12", "Approved"),
    ("5001", "بهای تمام‌شده کالای فروش‌رفته", "50", "هزینه‌ها", "01", 9_800_000_000, 9_800_000_000, 0, "IS", "Expenses", "13", "Approved"),
    ("5002", "حقوق و دستمزد", "50", "هزینه‌ها", "02", 3_900_000_000, 3_900_000_000, 0, "IS", "Expenses", "14", "Approved"),
    ("5003", "اجاره و اداری", "50", "هزینه‌ها", "03", 1_250_000_000, 1_250_000_000, 0, "IS", "Expenses", "15", "Approved"),
    ("5004", "هزینه استهلاک", "50", "هزینه‌ها", "04", 900_000_000, 900_000_000, 0, "IS", "Expenses", "16", "Approved"),
    ("5005", "هزینه‌های مالی", "50", "هزینه‌ها", "05", 1_150_000_000, 1_150_000_000, 0, "IS", "Expenses", "17", "Approved"),
    ("5006", "مالیات بر درآمد", "50", "هزینه‌ها", "06", 1_900_000_000, 1_900_000_000, 0, "IS", "Expenses", "18", "Approved"),
    # Intentionally unmapped suspense pair: balanced, but incomplete coverage.
    ("9001", "حساب موقت — قلم شناسایی‌نشده بدهکار", "90", "حساب‌های موقت", "01", 500_000_000, 500_000_000, 0, None, None, None, None),
    ("9002", "حساب موقت — قلم شناسایی‌نشده بستانکار", "90", "حساب‌های موقت", "02", -500_000_000, 0, 500_000_000, None, None, None, None),
]

_DEMO_NOTES = [
    ("BS", "Assets", "01", "نقد و بانک"),
    ("BS", "Assets", "02", "دریافتنی‌های تجاری"),
    ("BS", "Assets", "03", "موجودی‌ها"),
    ("BS", "Assets", "04", "پیش‌پرداخت‌ها"),
    ("BS", "Assets", "05", "دارایی‌های ثابت مشهود"),
    ("BS", "Liabilities", "06", "پرداختنی‌های تجاری"),
    ("BS", "Liabilities", "07", "تسهیلات مالی"),
    ("BS", "Liabilities", "08", "ذخیره مالیات"),
    ("BS", "Equity", "09", "سرمایه"),
    ("BS", "Equity", "10", "سود انباشته"),
    ("IS", "Revenue", "11", "درآمد عملیاتی"),
    ("IS", "Revenue", "12", "سایر درآمدها"),
    ("IS", "Expenses", "13", "بهای تمام‌شده"),
    ("IS", "Expenses", "14", "حقوق و دستمزد"),
    ("IS", "Expenses", "15", "هزینه‌های اداری و تشکیلاتی"),
    ("IS", "Expenses", "16", "استهلاک"),
    ("IS", "Expenses", "17", "هزینه‌های مالی"),
    ("IS", "Expenses", "18", "مالیات بر درآمد"),
]


def _row(sheet: str, values: dict) -> tuple:
    return tuple(values.get(header) for header in SHEET_HEADERS[sheet])


def build_demo_workbook() -> bytes:
    """Build the synthetic, balanced demo workbook fully in memory."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.properties.creator = "Aram Pilot Workbench (synthetic demo)"
    workbook.properties.title = "SYNTHETIC DEMO — NOT REAL FINANCIAL DATA"
    fixed = datetime(2026, 12, 3, tzinfo=UTC)
    workbook.properties.created = fixed
    workbook.properties.modified = fixed
    for name, headers in SHEET_HEADERS.items():
        workbook.create_sheet(name).append(headers)

    company = {
        "company_code": DEMO_COMPANY_CODE,
        "company_name": DEMO_COMPANY_NAME,
        "fiscal_year": DEMO_YEAR,
        "currency": "IRR",
        "unit": "ریال (ساختگی)",
        "prepared_by": "Aram Demo",
        "status": "Draft",
    }
    workbook["Company"].append(_row("Company", company))

    mapping_index = 0
    for (code, name, general, general_name, subsidiary, closing, debit, credit,
         statement, section, note_number, approval) in _DEMO_ACCOUNTS:
        opening = closing - debit + credit
        source_row = 100 + int(code)
        workbook["Accounts"].append(_row("Accounts", {
            "company_code": DEMO_COMPANY_CODE,
            "fiscal_year": DEMO_YEAR,
            "general_code": general,
            "general_name": general_name,
            "subsidiary_code": subsidiary,
            "subsidiary_name": name,
            "account_full_code": code,
            "account_name": name,
            "opening": opening,
            "debit": debit,
            "credit": credit,
            "closing": closing,
            "source_row": source_row,
            "row_status": "Reviewed",
            "closing_delta": 0,
        }))
        if statement is None:
            continue
        mapping_index += 1
        reviewed = approval in {"Reviewed", "Approved"}
        workbook["Mapping"].append(_row("Mapping", {
            "mapping_id": f"DM{mapping_index:03d}",
            "company_code": DEMO_COMPANY_CODE,
            "fiscal_year": DEMO_YEAR,
            "account_full_code": code,
            "account_level": "Subsidiary",
            "general_code": general,
            "subsidiary_code": subsidiary,
            "target_statement": statement,
            "statement_section": section,
            "note_number": note_number,
            "mapping_version": 1,
            "approval_status": approval,
            "reviewer": DEMO_REVIEWER if reviewed else None,
            "review_date": DEMO_REVIEW_DATE if reviewed else None,
            "source": "synthetic-demo",
            "validation_status": "Valid" if approval == "Approved" else "Pending",
        }))

    for statement, section, note_number, title in _DEMO_NOTES:
        workbook["Notes"].append(_row("Notes", {
            "company_code": DEMO_COMPANY_CODE,
            "fiscal_year": DEMO_YEAR,
            "statement": statement,
            "statement_section": section,
            "note_number": note_number,
            "note_title": title,
        }))

    workbook["Guide_FA"].append(("هشدار", "همهٔ ارقام این فایل ساختگی و غیرواقعی هستند."))
    workbook["Lists"].append(("demo", "SYNTHETIC"))

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()
