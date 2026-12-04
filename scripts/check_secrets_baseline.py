#!/usr/bin/env python3
"""Churn-free secret gate: fail only on secrets that are NOT baselined.

Runs `detect-secrets scan` (respects .gitignore) over the working tree and
compares every finding — as a (file, plugin type, hashed line) triple — with
the committed `.secrets.baseline`. Only *new* triples fail the gate, so
editing a file that already holds a reviewed false positive (test fixtures,
the CI PostgreSQL dummy password, documentation SHA-256 hashes) never
produces churn. Line-number drift is deliberately ignored.

False positives in *new* code are escaped inline with the native detect-secrets
marker:  # pragma: allowlist secret   (or: # pragma: allowlist nextline secret)

The baseline file excludes itself from the scan (`--exclude-files`): its
`hashed_secret` values and `"hashed_secret":` keys are, by construction,
secret-shaped, so scanning it would report 22 self-referential findings the
moment the file becomes tracked. The baseline is a reviewed collection of
findings, not new leakage.

After an intentional, reviewed change to what is allowed, regenerate:
    detect-secrets scan --exclude-files '^\\.secrets\\.baseline$' > .secrets.baseline
and review the diff before committing (never blanket-regenerate to silence
a real secret).

Usage (local or CI):
    pip install detect-secrets
    python scripts/check_secrets_baseline.py

Exit codes: 0 = no new secrets, 1 = new secrets found, 2 = setup problem.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / ".secrets.baseline"
# The baseline must not be scanned as a normal file: its hashed_secret values
# and keys are secret-shaped by construction (see module docstring).
BASELINE_EXCLUDE = r"^\.secrets\.baseline$"


def _triples(results: dict[str, Any]) -> set[tuple[str, str, str]]:
    return {
        (filename, secret["type"], secret["hashed_secret"])
        for filename, secrets in results.items()
        for secret in secrets
    }


def main() -> int:
    if not BASELINE.exists():
        print(
            "ERROR: .secrets.baseline is missing.\n"
            "Generate it with: detect-secrets scan "
            "--exclude-files '^\\.secrets\\.baseline$' > .secrets.baseline\n"
            "and commit the reviewed baseline.",
            file=sys.stderr,
        )
        return 2
    try:
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERROR: .secrets.baseline is not valid JSON: {exc}", file=sys.stderr)
        return 2

    try:
        scan = subprocess.run(
            ["detect-secrets", "scan", "--exclude-files", BASELINE_EXCLUDE],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        print(
            "ERROR: detect-secrets is not installed. Run: pip install detect-secrets",
            file=sys.stderr,
        )
        return 2
    if scan.returncode != 0:
        print(f"ERROR: detect-secrets scan failed:\n{scan.stderr}", file=sys.stderr)
        return 2

    fresh = json.loads(scan.stdout)
    known = _triples(baseline.get("results", {}))
    current = _triples(fresh.get("results", {}))
    new = sorted(current - known)

    if not new:
        print(
            f"Secret gate OK: {len(current)} baselined finding(s), 0 new."
        )
        return 0

    print(f"ERROR: {len(new)} new secret finding(s) not in .secrets.baseline:", file=sys.stderr)
    results = fresh.get("results", {})
    for filename, secret_type, hashed in new:
        line = next(
            (
                s.get("line_number", "?")
                for s in results.get(filename, [])
                if s["type"] == secret_type and s["hashed_secret"] == hashed
            ),
            "?",
        )
        print(f"  {filename}:{line} [{secret_type}]", file=sys.stderr)
    print(
        "\nFix: remove the secret, or mark a reviewed false positive inline with\n"
        "`# pragma: allowlist secret`. Do not regenerate the baseline to silence\n"
        "a real secret.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
