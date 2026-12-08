"""Parser-ready blank/sample workbooks and read-only ledger diagnostics."""

from io import BytesIO
from typing import Any

from openpyxl import Workbook

from aram_backend.ledger_parser import SkippedRow, parse_ledger

HEADERS = [
    "حساب",
    "kol",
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


def ledger_workbook(year: int, sample: bool) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Source"
    ws.sheet_view.rightToLeft = True
    ws.append(["قالب دفتر کل — نمونه‌ها صرفاً مصنوعی و آموزشی هستند؛ واحد ریال"])
    ws.append(HEADERS)
    if sample:
        # Clearly synthetic, balanced zero-profit teaching data; not owner data.
        for code, group, name, closing in (
            ("1101", "11", "نقد نمونه مصنوعی", 100000000),
            ("1101", "31", "سرمایه نمونه مصنوعی", -100000000),
            ("1101", "41", "فروش نمونه مصنوعی", -50000000),
            ("1101", "51", "هزینه نمونه مصنوعی", 50000000),
        ):
            ws.append(
                [
                    code,
                    group,
                    name,
                    year,
                    "O",
                    "",
                    "",
                    "",
                    "",
                    0,
                    max(closing, 0),
                    max(-closing, 0),
                    closing,
                ]
            )
    ws.freeze_panes = "A3"
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def preview_ledger(content: bytes, filename: str, year: int) -> dict[str, Any]:
    skipped: list[SkippedRow] = []
    records = list(parse_ledger(content, filename, tolerant=True, skipped=skipped))
    matching = [record for record in records if record.source_year == year]
    errors = [{"row": row.row_number, "reason": row.reason} for row in skipped]
    errors.extend(
        {
            "row": row.row_number,
            "reason": f"سال فایل {row.source_year} با سال انتخابی {year} یکسان نیست",
        }
        for row in records
        if row.source_year != year
    )
    if not records and not errors:
        errors.append({"row": 0, "reason": "فایل ردیف داده ندارد"})
    return {
        "rows_for_year": len(matching),
        "errors": errors,
        "can_import": bool(matching) and not errors,
        "rows": [
            {
                "row": row.row_number,
                "account": f"{row.general_code or ''}{row.account_code}",
                "name": row.account_name,
                "closing": str(row.closing),
            }
            for row in matching[:20]
        ],
    }
