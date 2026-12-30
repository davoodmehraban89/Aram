"""T1: installed EXE via Start Menu; original 1404 source import; external traffic denied."""

import hashlib
import json
import os
import subprocess
import time
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = root / "trial-evidence"
out.mkdir(exist_ok=True)
url_file = Path(os.environ["RUNNER_TEMP"]) / "aram-private-url.txt"
os.environ["ARAM_TEST_URL_FILE"] = str(url_file)
os.environ["BROWSER"] = f'"{os.sys.executable}" "{root / "packaging/capture_browser.py"}" %s'
os.environ["ARAM_DATA_DIR"] = str(Path(os.environ["RUNNER_TEMP"]) / "AramTrial-test")
shortcut = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Aram Trial/Aram Trial.lnk"
assert shortcut.is_file(), "Start Menu shortcut missing"

MAPPING_HEADERS = (
    "کد حساب", "T1_CODE", "جاری / سرمایه ای", "T4_CODE", "T4_NAME", "نوع",
    "کد يادداشت", "شرح يادداشت", "شرح يادداشت فرعی", "فرمول جاری عمرانی",
    "فرمول یادداشت اصلی", "فرمول یادداشت فرعی",
) + tuple(f"unused_{index}" for index in range(6))
SOURCE_HEADERS = (
    "یادداشت کل", "شرح کل", "یادداشت جزء", "جاری / سرمایه ای", "حساب",
    "نوع", "year", "kol", "KOL_NAME", "AccountId", "ACCOUNT_NAME",
    "T1_CODE", "T1_NAME", "T2_CODE", "T2_NAME", "T3_CODE", "T3_NAME",
    "T4_CODE", "T4_NAME", "OPENING", "Debit", "Credit", "PERIODTURNOVER",
    "CLOSING", "طبقه بندی", "مانده صورت مالی",
)
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def workbook_bytes(sheet_name, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def mapping_workbook():
    return workbook_bytes(
        "Data",
        [
            MAPPING_HEADERS,
            (
                "008161", "01", "جاری", "004", "تفصیل چهار", "O", "12",
                "عنوان یادداشت", "شرح فرعی", "1101O", "1101O6", "1101O6A",
                None, None, None, None, None, None,
            ),
        ],
    )


def source_workbook():
    return workbook_bytes(
        "Source",
        [
            [None] * 19 + ["=SUM(T3:T4)"],
            SOURCE_HEADERS,
            (
                "10", "عنوان یادداشت", "شرح فرعی", "جاری", "008161", "o", 1404,
                "07", "کل آزمایشی", "001", "حساب آزمایشی", "01", "تفصیل اول",
                "002", "تفصیل دوم", "03", "تفصیل سوم", "004", "تفصیل چهارم",
                "0", "100000000", "0", "100000000", "100000000", "طبقه",
                "100000000",
            ),
        ],
    )


def launch():
    url_file.unlink(missing_ok=True)
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", f'Start-Process -FilePath "{shortcut}"'],
        check=True,
    )
    deadline = time.monotonic() + 90
    while not url_file.exists():
        if time.monotonic() > deadline:
            raise AssertionError("No browser launch from installed Start Menu shortcut")
        time.sleep(0.5)
    return url_file.read_text(encoding="utf-8")


def headers(page):
    return page.evaluate(
        """() => ({
            Authorization: 'Bearer ' + sessionStorage.getItem('aram.token'),
            'X-Aram-Launch': sessionStorage.getItem('aram.launch')
        })"""
    )


def api(page, method, path, **kwargs):
    response = page.request.fetch(
        "http://127.0.0.1:8765/api/v1" + path,
        method=method,
        headers=headers(page),
        **kwargs,
    )
    assert response.ok, f"{method} {path}: HTTP {response.status} — {response.text()}"
    return response.json()


def login(page, first, period_label=None):
    if first:
        page.get_by_role("button", name="نخستین اجراست؟ مدیر اول را بسازید").click()
    page.get_by_label("نام کاربری", exact=True).fill("trial-reviewer")
    page.get_by_label("گذرواژه", exact=True).fill("synthetic-trial-test-password")
    page.get_by_role("button", name="ساخت مدیر و ورود" if first else "ورود", exact=True).click()
    if first:
        page.get_by_label("کد شرکت", exact=True).wait_for()
    else:
        page.get_by_label("باز کردن دورهٔ ذخیره‌شده").select_option(label=period_label)
        page.get_by_role("button", name="ساخت صورت‌های مالی", exact=True).wait_for()


def logout(page):
    page.get_by_role("button", name="خروج", exact=True).click()
    page.get_by_label("نام کاربری", exact=True).wait_for()


with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(accept_downloads=True)
    context.route(
        "**/*",
        lambda route: route.continue_()
        if route.request.url.startswith("http://127.0.0.1:8765/")
        else route.abort(),
    )
    page = context.new_page()
    page.goto(launch())
    page.get_by_text("راهنمای شروع", exact=True).wait_for()
    login(page, True)

    page.get_by_label("کد شرکت", exact=True).fill("fresh-synthetic")
    page.get_by_label("نام شرکت", exact=True).fill("دفتر آزمایشی ۱۴۰۴")
    page.get_by_label("سال مالی", exact=True).fill("1404")
    with page.expect_response(
        lambda response: response.url.endswith("/api/v1/companies")
        and response.request.method == "POST"
    ) as created_response:
        page.get_by_role("button", name="ایجاد", exact=True).click()
    year_id = created_response.value.json()["year_id"]
    page.get_by_label("فایل اصلی نگاشت ۱۴۰۴", exact=True).wait_for()

    # Reference catalog remains available offline and independent of note numbers.
    page.get_by_text("کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت", exact=True).click()
    page.get_by_label("مسیر مرور سرفصل‌ها", exact=True).select_option("current-assets")
    page.get_by_label("جست‌وجوی سرفصل مرجع", exact=True).fill("دریافتنی")
    page.get_by_text("دریافتنی‌های تجاری و سایر دریافتنی‌ها", exact=True).wait_for()
    assert page.get_by_text("دریافتنی‌های تجاری و سایر دریافتنی‌ها", exact=True).count() == 1
    page.get_by_label("مسیر مرور سرفصل‌ها", exact=True).select_option("noncurrent-assets")
    page.get_by_text("دریافتنی‌های تجاری و سایر دریافتنی‌ها", exact=True).wait_for()
    page.get_by_label("جست‌وجوی سرفصل مرجع", exact=True).fill("زمین")
    page.get_by_text("زمین", exact=True).wait_for()
    page.screenshot(path=str(out / "00-reference-catalog.png"), full_page=True)
    with page.expect_download() as reference_download:
        page.get_by_role("button", name="دریافت فهرست مرجع Excel ـ فقط برای مرور", exact=True).click()
    reference_file = out / "aram-reference-topics.xlsx"
    assert reference_download.value.suggested_filename == reference_file.name
    reference_download.value.save_as(reference_file)
    reference_wb = load_workbook(reference_file, read_only=True)
    reference_rows = list(reference_wb["ReferenceTopics"].values)
    assert len(reference_rows) == 149
    assert len({row[1] for row in reference_rows[1:]}) == 148
    assert all(row[5] is None and row[12] is False for row in reference_rows[1:])
    assert sum(row[8] == "note" for row in reference_rows[1:]) == 50
    assert any(row[1] == "proposed-dividends" and row[6] == 79 for row in reference_rows[1:])
    assert "Navigation" in reference_wb.sheetnames
    reference_wb.close()
    page.get_by_label("جست‌وجوی سرفصل مرجع", exact=True).fill("")
    page.get_by_label("مسیر مرور سرفصل‌ها", exact=True).select_option("")
    page.get_by_text("کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت", exact=True).click()

    # Import the canonical-shaped mapping workbook before the 1404 Source ledger.
    mapping = mapping_workbook()
    page.get_by_label("فایل اصلی نگاشت ۱۴۰۴", exact=True).set_input_files(
        {"name": "mapping_1404.xlsx", "mimeType": XLSX_MIME, "buffer": mapping}
    )
    page.get_by_role("button", name="پیش‌نمایش شیت Data", exact=True).click()
    page.get_by_text("آمادهٔ تأیید", exact=False).wait_for()
    page.get_by_role("button", name="تأیید و ثبت نسخه", exact=True).click()
    page.get_by_text("نسخهٔ ۱ با ۱ ردیف ثبت شد.", exact=True).wait_for()
    mapping_versions = api(page, "GET", f"/years/{year_id}/mapping-source/versions")
    assert len(mapping_versions) == 1
    mapping_version_id = mapping_versions[0]["mapping_version_id"]
    mapping_select = page.get_by_label("نسخه نگاشت مبنای ورود دفتر", exact=True)
    mapping_select.select_option(str(mapping_version_id))

    # Preview and commit the original 26-column Source workbook; no transformed CSV.
    source = source_workbook()
    page.get_by_label("فایل اصلی دفتر ۱۴۰۴", exact=True).set_input_files(
        {"name": "source_1404.xlsx", "mimeType": XLSX_MIME, "buffer": source}
    )
    page.get_by_role("button", name="پیش‌نمایش کل دفتر", exact=True).click()
    page.get_by_label("نتیجه پیش‌نمایش دفتر ۱۴۰۴", exact=True).wait_for()
    page.get_by_text("تطبیق یکتا: ۱", exact=False).wait_for()
    page.get_by_role("button", name="تأیید و ثبت نسخه دفتر", exact=True).click()
    page.get_by_text("نسخه دفتر ۱ با ۱ ردیف ثبت شد.", exact=True).wait_for()
    ledger_versions = api(page, "GET", f"/years/{year_id}/ledger-source/versions")
    assert len(ledger_versions) == 1 and ledger_versions[0]["row_count"] == 1
    page.get_by_role("button", name="مشاهده ردیف‌ها", exact=True).click()
    row_browser = page.locator("section[aria-label='مرور ردیف‌های ثبت‌شده']")
    row_browser.wait_for()
    row_browser.get_by_text("عنوان یادداشت", exact=False).wait_for()
    row_browser.get_by_text("شرح فرعی", exact=False).wait_for()
    row_browser.get_by_text("source_1404.xlsx", exact=False).wait_for()
    page.screenshot(path=str(out / "00-source-imported.png"), full_page=True)

    # Map one imported synthetic account and verify the actual statement lineage.
    queue = api(page, "GET", f"/years/{year_id}/unknown-accounts")
    assert queue["count"] > 0
    note = api(
        page,
        "POST",
        f"/years/{year_id}/notes",
        data={
            "note_number": "91",
            "title": "نقد و بانک آزمایشی",
            "statement": "BS",
            "section": "Assets",
        },
    )
    api(
        page,
        "POST",
        f"/years/{year_id}/mappings",
        data={
            "account_code": queue["accounts"][0]["account_full_code"],
            "target_note_id": note["note_id"],
        },
    )
    page.get_by_role("button", name="ساخت صورت‌های مالی", exact=True).click()
    page.get_by_text("91 — نقد و بانک آزمایشی", exact=True).wait_for()
    page.screenshot(path=str(out / "01-built.png"), full_page=True)
    page.get_by_role("row").filter(has_text="91 — نقد و بانک آزمایشی").get_by_role(
        "button", name="مشاهدهٔ منبع", exact=True
    ).click()
    page.get_by_text("source_1404.xlsx", exact=False).first.wait_for()
    page.screenshot(path=str(out / "02-lineage.png"), full_page=True)
    with page.expect_download() as pending:
        page.get_by_role("button", name="خروجی اکسل", exact=True).click()
    xlsx = out / "synthetic-statements.xlsx"
    pending.value.save_as(xlsx)
    workbook = load_workbook(xlsx)
    assert "BS" in workbook.sheetnames
    workbook.close()

    # Kill the installed process and verify the same saved source-backed 1404 period reopens.
    logout(page)
    context.close()
    subprocess.run(["taskkill", "/F", "/IM", "Aram.exe", "/T"], check=True, capture_output=True)
    time.sleep(2)
    context = browser.new_context()
    context.route(
        "**/*",
        lambda route: route.continue_()
        if route.request.url.startswith("http://127.0.0.1:8765/")
        else route.abort(),
    )
    page = context.new_page()
    page.goto(launch())
    login(page, False, "دفتر آزمایشی ۱۴۰۴ — 1404")
    page.get_by_text("91 — نقد و بانک آزمایشی", exact=True).wait_for()
    reopened = api(page, "GET", f"/years/{year_id}/ledger-source/versions")
    assert len(reopened) == 1
    assert reopened[0]["ledger_source_version_id"] == ledger_versions[0]["ledger_source_version_id"]
    assert reopened[0]["file_sha256"] == hashlib.sha256(source).hexdigest()
    page.get_by_role("button", name="مشاهده ردیف‌ها", exact=True).click()
    row_browser = page.locator("section[aria-label='مرور ردیف‌های ثبت‌شده']")
    row_browser.get_by_text("شرح فرعی", exact=False).wait_for()
    page.screenshot(path=str(out / "03-reopened.png"), full_page=True)
    browser.close()
    subprocess.run(["taskkill", "/F", "/IM", "Aram.exe", "/T"], capture_output=True)

url_file.unlink(missing_ok=True)
(out / "result.json").write_text(
    json.dumps(
        {
            "commit": os.environ["GITHUB_SHA"],
            "result": "PASS",
            "environment": "fresh GitHub Windows runner; installed app outbound denied by firewall, browser non-loopback requests aborted",
            "physical_offline_customer_vm": "NOT_TESTED",
            "steps": [
                "silent install + Start Menu launch",
                "offline reference catalog search + reference XLSX integrity",
                "mapping_1404.xlsx Data preview and immutable version confirmation",
                "source_1404.xlsx exact 26-column preview and versioned 1404 ledger import",
                "persisted row browser shows note and subnote destinations with source lineage",
                "unknown-account mapping + statement build + source drill-down + Excel export",
                "kill app + Start Menu restart + same saved source-backed 1404 period",
            ],
            "xlsx_sha256": hashlib.sha256(xlsx.read_bytes()).hexdigest(),
        },
        indent=2,
    ),
    encoding="utf-8",
)
