"""Deterministic, explicitly synthetic Pilot v0.2 sample (no source edits)."""

import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend/src"))
from aram_backend.pilot_workbook_v02 import HEADERS_V02
from openpyxl import Workbook


def build_template():
    book = Workbook()
    book.remove(book.active)
    examples = {
        "Company": {
            "company_code": "SYNTHETIC",
            "company_name": "نمونه ساختگی؛ داده واقعی نیست",
            "fiscal_year": 1404,
            "currency": "IRR",
            "unit": "rial",
            "status": "Draft",
        },
        "Accounts": {
            "company_code": "SYNTHETIC",
            "fiscal_year": 1404,
            "general_code": "01",
            "general_name": "ساختگی",
            "subsidiary_code": "001",
            "account_full_code": "01001",
            "account_name": "حساب ساختگی",
            "opening": "0",
            "debit": "1",
            "credit": "0",
            "closing": "1",
            "closing_delta": "0",
            "source_row": 3,
            "row_status": "Draft",
            "entry_type": "O",
        },
        "Notes": {
            "company_code": "SYNTHETIC",
            "fiscal_year": 1404,
            "statement": "BS",
            "statement_section": "Assets",
            "note_number": "1",
            "note_title": "یادداشت ساختگی",
        },
        "Mapping": {
            "company_code": "SYNTHETIC",
            "fiscal_year": 1404,
            "mapping_id": "SYNTHETIC-M1",
            "account_full_code": "01001",
            "account_level": "Subsidiary",
            "general_code": "01",
            "subsidiary_code": "001",
            "target_statement": "BS",
            "statement_section": "Assets",
            "note_number": "1",
            "mapping_version": 1,
            "approval_status": "Draft",
            "source": "Synthetic",
            "validation_status": "Unreviewed",
            "entry_type": "O",
            "cap_class": "Current",
            "note_status": "Mapped",
        },
        "Test_Log": {
            "tester": "Synthetic",
            "feature": "نمونه ساختگی",
            "expected_result": "بازبینی لازم است",
            "status": "NotRun",
        },
        "Checks": {
            "check_code": "SYNTHETIC",
            "check_name": "کنترل ساختگی",
            "status": "NotRun",
        },
        "Guide_FA": {
            "section": "نسخه ۰٫۲ — نمونه ساختگی",
            "instruction": "تمام ردیف‌های نمونه ساختگی‌اند؛ پیش از ورود داده واقعی حذف شوند. کدها متن هستند. تکرار حساب هشدار است؛ ردیف منبع در هر شرکت و سال یکتا باشد. نوع ثبت بزرگ‌نویسی شود. سال‌های فایل جداگانه نگهداری و سال قبل مقایسه‌ای علامت‌گذاری می‌شود. حساب سیستمی فقط از تنظیمات معتبر مستثناست؛ Unresolved اجازه استفاده مالی نیست.",
        },
        "Lists": {"list_name": "note_status", "value": "Unresolved"},
    }
    for name, headers in HEADERS_V02.items():
        sheet = book.create_sheet(name)
        sheet.sheet_view.rightToLeft = True
        sheet.append(headers)
        sheet.append([examples[name].get(field) for field in headers])
        sheet.freeze_panes = "A2"
    book.properties.created = book.properties.modified = datetime(2000, 1, 1)
    raw = BytesIO()
    book.save(raw)
    # Remove timestamp variability from ZIP metadata as well as workbook props.
    result = BytesIO()
    with ZipFile(raw) as source, ZipFile(result, "w", ZIP_DEFLATED) as target:
        for name in sorted(source.namelist()):
            info = ZipInfo(name, (2000, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            data = source.read(name)
            if name == "docProps/core.xml":
                import re

                data = re.sub(
                    rb"(<dcterms:modified[^>]*>).*?(</dcterms:modified>)",
                    rb"\g<1>2000-01-01T00:00:00Z\g<2>",
                    data,
                )
            target.writestr(info, data)
    return result.getvalue()


if __name__ == "__main__":
    import hashlib

    target = Path("samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx")
    target.write_bytes(build_template())
    print("TEMPLATE_V02_SHA256", hashlib.sha256(target.read_bytes()).hexdigest())
