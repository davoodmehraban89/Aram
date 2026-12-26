"""Fail-closed tests for the temporary, CVE-specific dependency audit gate."""

import importlib.util
from pathlib import Path

_script = Path(__file__).resolve().parents[1] / "scripts" / "check_pip_audit.py"
_spec = importlib.util.spec_from_file_location("check_pip_audit", _script)
if _spec is None or _spec.loader is None:
    raise RuntimeError("could not load the CI audit gate script")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
assess_report = _module.assess_report


def report(*, version="13.0.0", cve="CVE-2026-137940", fix_versions=None):
    return [
        {
            "name": "Pillow",
            "version": version,
            "vulns": [
                {
                    "id": cve,
                    "fix_versions": [] if fix_versions is None else fix_versions,
                    "aliases": ["GHSA-rr9w-vmjp-9cg9"],
                }
            ],
        }
    ]


def test_only_the_unfixed_pillow_advisory_is_temporarily_accepted():
    accepted, message = assess_report(report())
    assert accepted
    assert "TEMPORARY EXCEPTION" in message


def test_gate_fails_when_advisory_disappears():
    accepted, message = assess_report([])
    assert not accepted
    assert "stale" in message


def test_gate_fails_when_a_fixed_version_is_published():
    accepted, message = assess_report(report(fix_versions=["13.1.0"]))
    assert not accepted
    assert "fix version" in message


def test_gate_fails_when_pillow_version_changes_without_review():
    accepted, message = assess_report(report(version="13.0.1"))
    assert not accepted
    assert "outside the temporary exception" in message


def test_gate_fails_for_an_unrelated_vulnerability():
    accepted, message = assess_report(report(cve="CVE-2099-00001"))
    assert not accepted
    assert "outside the temporary exception" in message


def test_gate_fails_if_any_second_vulnerability_is_present():
    candidate = report()
    candidate.append(
        {"name": "other-package", "version": "1.0", "vulns": [{"id": "CVE-2099-00002"}]}
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "count" in message


def test_gate_fails_closed_for_malformed_audit_output():
    accepted, message = assess_report({"dependencies": []})
    assert not accepted
    assert "fail closed" in message
