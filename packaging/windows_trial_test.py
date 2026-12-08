"""T1: installed EXE via real Start Menu link; external app/browser traffic denied."""
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from openpyxl import load_workbook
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


def launch():
    url_file.unlink(missing_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-Command", f'Start-Process -FilePath "{shortcut}"'], check=True)
    deadline = time.monotonic() + 90
    while not url_file.exists():
        if time.monotonic() > deadline:
            raise AssertionError("No browser launch from installed Start Menu shortcut")
        time.sleep(0.5)
    return url_file.read_text(encoding="utf-8")


def login(page, first):
    if first:
        page.get_by_role("button", name="نخستین اجراست؟ مدیر اول را بسازید").click()
    page.get_by_label("نام کاربری", exact=True).fill("trial-reviewer")
    page.get_by_label("گذرواژه", exact=True).fill("synthetic-trial-test-password")
    page.get_by_role("button", name="ساخت مدیر و ورود" if first else "ورود", exact=True).click()
    if not first:
        page.get_by_label("باز کردن دورهٔ ذخیره‌شده").select_option(label="آموزش مصنوعی کاربر تازه — 1404")
    if not first:
        page.get_by_role("button", name="ساخت صورت‌های مالی", exact=True).wait_for()


with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(accept_downloads=True)
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith("http://127.0.0.1:8765/") else route.abort())
    page = context.new_page()
    page.goto(launch())
    page.get_by_text("راهنمای شروع", exact=True).wait_for()
    login(page, True)
    page.get_by_label("کد شرکت", exact=True).fill("fresh-synthetic")
    page.get_by_label("نام شرکت", exact=True).fill("آموزش مصنوعی کاربر تازه")
    page.get_by_label("سال مالی", exact=True).fill("1404")
    page.get_by_role("button", name="ایجاد", exact=True).click()
    page.get_by_text("حساب نگاشت‌نشده‌ای وجود ندارد.", exact=True).wait_for()
    with page.expect_download() as pending:
        page.get_by_role("button", name="دانلود نمونهٔ مصنوعی دفتر", exact=True).click()
    sample = out / "aram-ledger-synthetic.xlsx"
    assert pending.value.suggested_filename == sample.name
    pending.value.save_as(sample)
    page.get_by_label("فایل دفتر کل", exact=True).set_input_files(sample)
    page.get_by_role("button", name="پیش‌نمایش دفتر", exact=True).click()
    page.get_by_text("آمادهٔ ثبت", exact=False).wait_for()
    page.get_by_role("button", name="درون‌ریزی", exact=True).click()
    # Queue must refresh automatically after import; no reload or period reselection.
    for code, number, title, statement, section in (
        ("111101", "1", "نقد و بانک نمونه", "BS", "Assets"),
        ("311101", "2", "سرمایه نمونه", "BS", "Equity"),
        ("411101", "3", "فروش نمونه", "IS", "Revenue"),
        ("511101", "4", "هزینه نمونه", "IS", "Expenses"),
    ):
        page.get_by_label("شمارهٔ یادداشت", exact=True).fill(number)
        page.get_by_label("عنوان یادداشت", exact=True).fill(title)
        page.get_by_role("combobox", name="صورت مالی", exact=True).select_option(statement)
        page.get_by_label("بخش", exact=True).fill(section)
        page.get_by_role("row").filter(has=page.get_by_role("cell", name=code, exact=True)).get_by_role("button", name="نگاشت به یادداشت بالا", exact=True).click()
        page.get_by_text(f"حساب {code} به یادداشت {number} نگاشت شد.", exact=True).wait_for()
    page.get_by_text("حساب نگاشت‌نشده‌ای وجود ندارد.", exact=True).wait_for()
    page.screenshot(path=str(out / "00-fresh-import-mapped.png"), full_page=True)
    page.get_by_role("button", name="ساخت صورت‌های مالی", exact=True).click()
    page.get_by_text("1 — نقد و بانک نمونه", exact=True).wait_for()
    page.get_by_role("button", name="IS", exact=True).click()
    page.get_by_text("3 — فروش نمونه", exact=True).wait_for()
    page.screenshot(path=str(out / "00-income-statement.png"), full_page=True)
    page.get_by_role("button", name="BS", exact=True).click()
    page.screenshot(path=str(out / "01-built.png"), full_page=True)
    # Current-period drilldown is the statement label button, not prior-period button.
    page.get_by_role("row").filter(has_text="1 — نقد و بانک نمونه").get_by_role("button", name="مشاهدهٔ منبع", exact=True).click()
    page.get_by_text(sample.name, exact=False).first.wait_for()
    page.screenshot(path=str(out / "02-lineage.png"), full_page=True)
    with page.expect_download() as pending:
        page.get_by_role("button", name="خروجی اکسل", exact=True).click()
    download = pending.value
    assert download.suggested_filename.endswith(".xlsx")
    xlsx = out / "synthetic-statements.xlsx"
    download.save_as(xlsx)
    workbook = load_workbook(xlsx)
    assert "BS" in workbook.sheetnames and "IS" in workbook.sheetnames
    workbook.close()
    context.close()
    subprocess.run(["taskkill", "/F", "/IM", "Aram.exe", "/T"], check=True, capture_output=True)
    time.sleep(2)
    context = browser.new_context()
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith("http://127.0.0.1:8765/") else route.abort())
    page = context.new_page()
    page.goto(launch())
    login(page, False)
    page.get_by_text("1 — نقد و بانک نمونه", exact=True).wait_for()
    page.screenshot(path=str(out / "03-reopened.png"), full_page=True)
    browser.close()
    subprocess.run(["taskkill", "/F", "/IM", "Aram.exe", "/T"], capture_output=True)
url_file.unlink(missing_ok=True)
(out / "result.json").write_text(json.dumps({"commit": os.environ["GITHUB_SHA"], "result": "PASS", "environment": "fresh GitHub Windows runner; installed app outbound denied by firewall, browser non-loopback requests aborted", "physical_offline_customer_vm": "NOT_TESTED", "steps": ["silent install + Start Menu launch", "bootstrap + new empty company/year + app-downloaded synthetic XLSX + preview + strict import + automatic mapping queue refresh + UI mapping + BS/IS build", "lineage + valid XLSX", "kill app + Start Menu restart + same saved period"], "xlsx_sha256": hashlib.sha256(xlsx.read_bytes()).hexdigest()}, indent=2), encoding="utf-8")
