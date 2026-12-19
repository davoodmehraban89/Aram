"""Two-phase installed-EXE test. No application modules are imported by T1."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from windows_upgrade_snapshot import assert_retained, snapshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "trial-evidence"
OUT.mkdir(exist_ok=True)
DATA = Path(os.environ["APPDATA"]) / "AramTrial"
URL_FILE = Path(os.environ["RUNNER_TEMP"]) / "aram-upgrade-private-url.txt"
SHORTCUT = (
    Path(os.environ["APPDATA"])
    / "Microsoft/Windows/Start Menu/Programs/Aram Trial/Aram Trial.lnk"
)
PHASE = sys.argv[1]
assert PHASE in {"seed", "verify"}
os.environ.pop("ARAM_DATA_DIR", None)
os.environ["ARAM_TEST_URL_FILE"] = str(URL_FILE)
os.environ["BROWSER"] = (
    f'"{sys.executable}" "{ROOT / "packaging/capture_browser.py"}" %s'
)
# Test-only synthetic credentials; never customer credentials.
PASSWORD = "synthetic-upgrade-test-password"  # pragma: allowlist secret -- synthetic CI accounts only


def launch():
    URL_FILE.unlink(missing_ok=True)
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            f'Start-Process -FilePath "{SHORTCUT}"',
        ],
        check=True,
    )
    deadline = time.monotonic() + 90
    while not URL_FILE.exists():
        if time.monotonic() > deadline:
            raise AssertionError("Start Menu launch did not open browser")
        time.sleep(0.5)
    return URL_FILE.read_text(encoding="utf-8")


def headers(page):
    return page.evaluate("""() => ({Authorization: 'Bearer '+sessionStorage.getItem('aram.token'),
      'X-Aram-Launch': sessionStorage.getItem('aram.launch')})""")


def api(page, method, path, **kwargs):
    response = page.request.fetch(
        "http://127.0.0.1:8765/api/v1" + path,
        method=method,
        headers=headers(page),
        **kwargs,
    )
    assert response.ok, f"{method} {path}: HTTP {response.status}"
    return response.json()


def login(page, username, bootstrap=False):
    if bootstrap:
        page.get_by_role(
            "button", name="نخستین اجراست؟ مدیر اول را بسازید", exact=True
        ).click()
    page.get_by_label("نام کاربری", exact=True).fill(username)
    page.get_by_label("گذرواژه", exact=True).fill(PASSWORD)
    page.get_by_role(
        "button", name="ساخت مدیر و ورود" if bootstrap else "ورود", exact=True
    ).click()
    page.get_by_label("کد شرکت", exact=True).wait_for()


def logout(page):
    page.get_by_role("button", name="خروج", exact=True).click()
    page.get_by_label("نام کاربری", exact=True).wait_for()


def saved_period(page):
    page.get_by_label("باز کردن دورهٔ ذخیره‌شده").select_option(
        label="Synthetic upgrade preservation — 1404"
    )
    page.get_by_text("91 — Upgrade cash", exact=True).wait_for()


page = None
try:
    expected = None
    if PHASE == "verify":
        expected = json.loads((OUT / "upgrade-before.json").read_text(encoding="utf-8"))
        assert snapshot(DATA) == expected["snapshot"], (
            "Installer changed retained data before launch"
        )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(accept_downloads=True)
        context.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith("http://127.0.0.1:8765/")
                else route.abort()
            ),
        )
        page = context.new_page()
        page.goto(launch())
        login(page, "upgrade-admin", bootstrap=PHASE == "seed")
        if PHASE == "seed":
            api(
                page,
                "POST",
                "/users",
                data={
                    "username": "upgrade-user",
                    "password": PASSWORD,
                    "role": "preparer",
                },
            )
            period = api(
                page,
                "POST",
                "/companies",
                data={
                    "code": "upgrade-synthetic",
                    "name": "Synthetic upgrade preservation",
                    "year": 1404,
                },
            )
            year = period["year_id"]
            # Old installer has no template endpoint. Use a clearly synthetic CSV
            # through its real import API, retaining the source bytes for comparison.
            content = "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n1101,11,Upgrade synthetic cash,1404,O,,,,,0,100000000,0,100000000\n1101,31,Upgrade synthetic equity,1404,O,,,,,0,0,100000000,-100000000\n"
            api(
                page,
                "POST",
                f"/years/{year}/ledger",
                multipart={
                    "file": {
                        "name": "upgrade-synthetic.csv",
                        "mimeType": "text/csv",
                        "buffer": content.encode("utf-8-sig"),
                    }
                },
            )
            for code, number, title, section in (
                ("111101", "91", "Upgrade cash", "Assets"),
                ("311101", "92", "Upgrade equity", "Equity"),
            ):
                note = api(
                    page,
                    "POST",
                    f"/years/{year}/notes",
                    data={
                        "note_number": number,
                        "title": title,
                        "statement": "BS",
                        "section": section,
                    },
                )
                api(
                    page,
                    "POST",
                    f"/years/{year}/mappings",
                    data={"account_code": code, "target_note_id": note["note_id"]},
                )
            api(page, "POST", f"/years/{year}/statements/build")
            # Reload to fetch the newly created saved period into the UI.
            page.reload()
            saved_period(page)
        else:
            health = api(page, "GET", "/health")
            assert health["version"] == "0.1.1"
            saved_period(page)
        page.screenshot(path=str(OUT / f"upgrade-{PHASE}-admin.png"), full_page=True)
        logout(page)
        login(page, "upgrade-user")
        saved_period(page)
        page.get_by_role("row").filter(has_text="91 — Upgrade cash").get_by_role(
            "button", name="مشاهدهٔ منبع", exact=True
        ).click()
        page.get_by_text("upgrade-synthetic.csv", exact=False).first.wait_for()
        with page.expect_download() as pending:
            page.get_by_role("button", name="خروجی اکسل", exact=True).click()
        pending.value.save_as(OUT / f"upgrade-{PHASE}-statements.xlsx")
        page.screenshot(path=str(OUT / f"upgrade-{PHASE}-user.png"), full_page=True)
        browser.close()
    subprocess.run(
        ["taskkill", "/F", "/IM", "Aram.exe", "/T"], check=True, capture_output=True
    )
    current = snapshot(DATA)
    if PHASE == "seed":
        assert current["tables"]["users"]["count"] == 2
        assert current["tables"]["ledger_balances"]["count"] >= 2
        shutil.copytree(
            DATA, Path(os.environ["RUNNER_TEMP"]) / "aram-pre-upgrade-backup"
        )
        (OUT / "upgrade-before.json").write_text(
            json.dumps({"snapshot": current}, indent=2), encoding="utf-8"
        )
    else:
        assert_retained(expected["snapshot"], current)
        (OUT / "upgrade-result.json").write_text(
            json.dumps(
                {
                    "result": "PASS",
                    "commit": os.environ["GITHUB_SHA"],
                    "version": "0.1.1",
                    "upgrade_from": json.loads(
                        (ROOT / "packaging/upgrade_baseline.json").read_text(
                            encoding="utf-8"
                        )
                    ),
                    "physical_offline_customer_vm": "NOT_TESTED",
                    "steps": [
                        "exact previous installer hash verified",
                        "old EXE Start Menu bootstrap + own company/year/import/notes/mappings/build",
                        "same admin and preparer login before upgrade",
                        "stop + private backup + install over existing app without uninstall",
                        "default APPDATA data path unchanged before first new launch",
                        "same admin/preparer login + saved period + lineage + export",
                        "all retained columns and source-store hashes unchanged",
                        "new ledger T5 fields initialized empty if introduced by migration",
                    ],
                    "snapshot": current,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
except Exception:  # noqa: BLE001 -- sanitize all verifier failures without leaking launch tokens
    import re
    import traceback

    report = re.sub(r"#launch=[^\s\"']+", "#launch=REDACTED", traceback.format_exc())
    (OUT / f"upgrade-{PHASE}-diagnostic.txt").write_text(report, encoding="utf-8")
    raise SystemExit(1)
finally:
    URL_FILE.unlink(missing_ok=True)
