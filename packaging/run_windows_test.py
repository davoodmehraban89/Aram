"""Capture sanitized Windows test diagnostics, never the private launch URL."""
import re
import runpy
import sys
import traceback
from pathlib import Path

out = Path("trial-evidence")
out.mkdir(exist_ok=True)
try:
    runpy.run_path("packaging/windows_trial_test.py", run_name="__main__")
except Exception:
    details = []
    tb = sys.exc_info()[2]
    while tb:
        page = tb.tb_frame.f_globals.get("page")
        if page is not None:
            try:
                details.append(page.locator("body").inner_text())
                page.screenshot(path=str(out / "failure.png"), full_page=True)
            except Exception:
                pass
            break
        tb = tb.tb_next
    report = re.sub(r"#launch=[^\s\"']+", "#launch=REDACTED", traceback.format_exc() + "\nPAGE:\n" + "\n".join(details))
    (out / "diagnostic.txt").write_text(report, encoding="utf-8")
    raise SystemExit(1)
else:
    (out / "diagnostic.txt").write_text("PASS: installed Start Menu workflow completed", encoding="utf-8")
