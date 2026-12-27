"""Narrow, self-removing pip-audit exception for an upstream-unfixed Pillow CVE.

This is CI-only. It accepts exactly CVE-2026-137940 on Pillow 13.0.0 while
pip-audit reports no fixed version. Any other finding, a published fix, a
changed Pillow version, or disappearance of the advisory fails closed and
requires removal of this exception plus restoration of plain pip-audit.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

EXPECTED_PACKAGE = "pillow"
EXPECTED_VERSION = "13.0.0"
EXPECTED_CVE = "CVE-2026-137940"


def _local_project_identity() -> tuple[str, str]:
    """Return the normalized project name and exact expected self-skip reason."""
    project_file = Path(__file__).resolve().parents[1] / "pyproject.toml"
    try:
        project = tomllib.loads(project_file.read_text(encoding="utf-8")).get("project")
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"could not read backend project identity: {exc}") from exc
    if not isinstance(project, dict):
        raise ValueError("backend pyproject.toml has no project table")
    name = project.get("name")
    version = project.get("version")
    if not isinstance(name, str) or not name or not isinstance(version, str) or not version:
        raise ValueError("backend project name/version is missing")
    normalized_name = re.sub(r"[-_.]+", "-", name).lower()
    reason = (
        "Dependency not found on PyPI and could not be audited: "
        f"{name} ({version})"
    )
    return normalized_name, reason


def assess_report(report: Any) -> tuple[bool, str]:
    """Accept only the one documented advisory while it has no fix version."""
    # pip-audit JSON is an envelope object with dependencies and fixes arrays.
    if not isinstance(report, dict):
        return False, "pip-audit JSON root is not an object; fail closed"
    dependencies = report.get("dependencies")
    if not isinstance(dependencies, list):
        return False, "pip-audit JSON has no dependencies list; fail closed"
    fixes = report.get("fixes")
    if not isinstance(fixes, list):
        return False, "pip-audit JSON has no fixes list; fail closed"
    if fixes:
        return False, "pip-audit returned unexpected fix actions without --fix; fail closed"

    try:
        local_project_name, local_skip_reason = _local_project_identity()
    except ValueError as exc:
        return False, f"{exc}; fail closed"

    local_project_skips = 0
    findings: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            return False, "pip-audit returned a malformed dependency record"
        if "skip_reason" in dependency:
            name = dependency.get("name")
            reason = dependency.get("skip_reason")
            normalized_name = (
                re.sub(r"[-_.]+", "-", name).lower()
                if isinstance(name, str)
                else ""
            )
            if (
                normalized_name == local_project_name
                and reason == local_skip_reason
                and set(dependency) == {"name", "skip_reason"}
            ):
                local_project_skips += 1
                if local_project_skips == 1:
                    continue
                return False, "pip-audit reported the local project skip more than once"
            return False, (
                f"pip-audit skipped dependency {name or '<unknown>'}: "
                f"{reason or 'unspecified'}"
            )
        if not isinstance(dependency.get("name"), str) or not dependency.get("name"):
            return False, "pip-audit returned a dependency without a valid name"
        if not isinstance(dependency.get("version"), str) or not dependency.get("version"):
            return False, "pip-audit returned a dependency without a valid version"
        vulnerabilities = dependency.get("vulns")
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
            f"finding is outside the temporary exception: {package} {version} {vulnerability_id}"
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


def assess_source_tree(source_root: Path) -> tuple[bool, str]:
    """Fail closed if runtime backend code starts using Pillow ImageMath."""
    if not source_root.is_dir():
        return False, f"runtime source directory is missing: {source_root}"
    try:
        source_files = sorted(source_root.rglob("*.py"))
        if not source_files:
            return False, "runtime source tree contains no Python modules"
        for source_file in source_files:
            if "ImageMath" in source_file.read_text(encoding="utf-8"):
                return False, (
                    "Pillow ImageMath reference found in runtime source: "
                    f"{source_file.relative_to(source_root)}"
                )
    except OSError as exc:
        return False, f"could not inspect runtime source tree: {exc}"
    return True, f"source guard passed: no ImageMath reference in {len(source_files)} modules"


def main() -> int:
    source_root = Path(__file__).resolve().parents[1] / "src" / "aram_backend"
    source_ok, source_message = assess_source_tree(source_root)
    print(source_message, file=sys.stdout if source_ok else sys.stderr)
    if not source_ok:
        return 1

    # Do not use pip-audit --strict here: strict mode exits before emitting its
    # JSON report when a dependency is skipped. We need the structured
    # skip_reason record so this gate can reject it explicitly and fail closed.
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
        stderr_detail = result.stderr.strip()
        detail = f"; pip-audit stderr: {stderr_detail}" if stderr_detail else ""
        print(f"pip-audit did not return valid JSON: {exc}{detail}", file=sys.stderr)
        return 1
    accepted, message = assess_report(report)
    print(message, file=sys.stdout if accepted else sys.stderr)
    return 0 if accepted and result.returncode == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
