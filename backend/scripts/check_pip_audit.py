"""Narrow, self-removing pip-audit exception for an upstream-unfixed Pillow CVE.

This is CI-only. It accepts exactly CVE-2026-137940 on Pillow 13.0.0 while
pip-audit reports no fixed version. Any other finding, a published fix, a
changed Pillow version, or disappearance of the advisory fails closed and
requires removal of this exception plus restoration of plain pip-audit.
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

EXPECTED_PACKAGE = "pillow"
EXPECTED_VERSION = "13.0.0"
EXPECTED_CVE = "CVE-2026-137940"


def assess_report(report: dict[str, Any]) -> tuple[bool, str]:
    """Accept only the one documented advisory while it has no fix version."""
    dependencies = report.get("dependencies")
    if not isinstance(dependencies, list):
        return False, "pip-audit JSON has no dependencies list; fail closed"

    findings: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            return False, "pip-audit returned a malformed dependency record"
        vulnerabilities = dependency.get("vulns", [])
        if not isinstance(vulnerabilities, list):
            return False, "pip-audit returned a malformed vulnerability list"
        for vulnerability in vulnerabilities:
            if not isinstance(vulnerability, dict):
                return False, "pip-audit returned a malformed vulnerability record"
            findings.append((dependency, vulnerability))

    if not findings:
        return False, (
            "temporary Pillow exception is stale: the advisory is no longer reported; "
            "remove this gate and restore plain pip-audit"
        )
    if len(findings) != 1:
        return False, f"unexpected vulnerability count ({len(findings)}); no exception applies"

    dependency, vulnerability = findings[0]
    package = str(dependency.get("name", "")).lower().replace("_", "-")
    version = str(dependency.get("version", ""))
    vulnerability_id = str(vulnerability.get("id", ""))
    fix_versions = vulnerability.get("fix_versions")

    if (package, version, vulnerability_id) != (
        EXPECTED_PACKAGE,
        EXPECTED_VERSION,
        EXPECTED_CVE,
    ):
        return False, (
            "finding is outside the temporary exception: "
            f"{package} {version} {vulnerability_id}"
        )
    if fix_versions != []:
        return False, (
            "a fix version is now reported (or fix_versions is missing); "
            "upgrade Pillow and remove this exception"
        )
    return True, (
        "TEMPORARY EXCEPTION: only Pillow 13.0.0 / CVE-2026-137940 is present, "
        "and pip-audit reports no fixed version. Re-evaluated on every CI run."
    )


def main() -> int:
    result = subprocess.run(
        ["pip-audit", "--progress-spinner", "off", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        print(
            f"pip-audit execution failed ({result.returncode}): {result.stderr.strip()}",
            file=sys.stderr,
        )
        return 1
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        print(f"pip-audit did not return valid JSON: {exc}", file=sys.stderr)
        return 1
    if not isinstance(report, dict):
        print("pip-audit JSON root is not an object; fail closed", file=sys.stderr)
        return 1

    accepted, message = assess_report(report)
    print(message, file=sys.stdout if accepted else sys.stderr)
    return 0 if accepted and result.returncode == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
