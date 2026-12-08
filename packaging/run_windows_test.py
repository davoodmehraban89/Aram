"""Capture sanitized Windows test diagnostics, never the private launch URL."""
import re
import runpy
import traceback
from pathlib import Path

out = Path("trial-evidence")
out.mkdir(exist_ok=True)
try:
    runpy.run_path("packaging/windows_trial_test.py", run_name="__main__")
except Exception:
    report = re.sub(r"#launch=[^\s\"']+", "#launch=REDACTED", traceback.format_exc())
    (out / "diagnostic.txt").write_text(report, encoding="utf-8")
    raise SystemExit(1)
else:
    (out / "diagnostic.txt").write_text("PASS: installed Start Menu workflow completed", encoding="utf-8")
