"""Fail-closed tests for the temporary, CVE-specific dependency audit gate."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

_script = Path(__file__).resolve().parents[1] / "scripts" / "check_pip_audit.py"
_spec = importlib.util.spec_from_file_location("check_pip_audit", _script)
if _spec is None or _spec.loader is None:
    raise RuntimeError("could not load the CI audit gate script")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
assess_report = _module.assess_report
assess_source_tree = _module.assess_source_tree


def report(*, version="13.0.0", cve="CVE-2026-137940", fix_versions=None):
    return {
        "dependencies": [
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
        ],
        "fixes": [],
    }


def test_only_the_unfixed_pillow_advisory_is_temporarily_accepted():
    accepted, message = assess_report(report())
    assert accepted
    assert "TEMPORARY EXCEPTION" in message


def test_gate_allows_only_the_exact_local_project_pypi_skip():
    project_name, skip_reason = _module._local_project_identity()
    candidate = report()
    candidate["dependencies"].append(
        {"name": project_name, "skip_reason": skip_reason}
    )
    accepted, message = assess_report(candidate)
    assert accepted, message


def test_gate_rejects_local_project_skip_with_a_changed_version():
    project_name, skip_reason = _module._local_project_identity()
    candidate = report()
    candidate["dependencies"].append(
        {"name": project_name, "skip_reason": f"{skip_reason} (unverified)"}
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "skipped dependency" in message


def test_gate_rejects_duplicate_local_project_skip_records():
    project_name, skip_reason = _module._local_project_identity()
    candidate = report()
    candidate["dependencies"].extend(
        [
            {"name": project_name, "skip_reason": skip_reason},
            {"name": project_name, "skip_reason": skip_reason},
        ]
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "more than once" in message


def test_gate_rejects_local_project_skip_with_unexpected_fields():
    project_name, skip_reason = _module._local_project_identity()
    candidate = report()
    candidate["dependencies"].append(
        {"name": project_name, "skip_reason": skip_reason, "vulns": []}
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "skipped dependency" in message


def test_gate_fails_when_advisory_disappears():
    accepted, message = assess_report({"dependencies": [], "fixes": []})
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
    candidate["dependencies"].append(
        {"name": "other-package", "version": "1.0", "vulns": [{"id": "CVE-2099-00002"}]}
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "count" in message


def test_gate_rejects_skipped_dependencies_even_with_the_allowed_cve():
    candidate = report()
    candidate["dependencies"].append(
        {"name": "unresolved-package", "skip_reason": "dependency metadata unavailable"}
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "skipped dependency unresolved-package" in message


def test_gate_rejects_unexpected_fix_actions():
    candidate = report()
    candidate["fixes"].append(
        {"name": "pillow", "old_version": "13.0.0", "new_version": "13.1.0"}
    )
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "unexpected fix actions" in message


def test_gate_rejects_dependencies_without_a_vulnerability_list():
    candidate = report()
    candidate["dependencies"].append({"name": "unresolved-package", "version": "1.0"})
    accepted, message = assess_report(candidate)
    assert not accepted
    assert "malformed vulnerability list" in message


def test_main_preserves_structured_skip_records_for_fail_closed_review(monkeypatch, capsys):
    candidate = report()
    candidate["dependencies"].append(
        {"name": "unresolved-package", "skip_reason": "dependency metadata unavailable"}
    )
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(
            returncode=1,
            stdout=json.dumps(candidate),
            stderr="Found 1 known vulnerability in 1 package",
        )

    monkeypatch.setattr(_module.subprocess, "run", fake_run)
    assert _module.main() == 1
    assert "--strict" not in calls[0][0]
    assert "skipped dependency unresolved-package" in capsys.readouterr().err


def test_gate_fails_closed_for_malformed_audit_output():
    accepted, message = assess_report({})
    assert not accepted
    assert "fail closed" in message


def test_source_guard_rejects_a_new_imagemath_reference(tmp_path):
    source_root = tmp_path / "aram_backend"
    source_root.mkdir()
    (source_root / "unsafe.py").write_text("from PIL import ImageMath\n", encoding="utf-8")
    accepted, message = assess_source_tree(source_root)
    assert not accepted
    assert "unsafe.py" in message


def test_source_guard_passes_without_imagemath_references(tmp_path):
    source_root = tmp_path / "aram_backend"
    source_root.mkdir()
    (source_root / "safe.py").write_text("from fpdf import FPDF\n", encoding="utf-8")
    accepted, message = assess_source_tree(source_root)
    assert accepted
    assert "1 modules" in message


def test_current_runtime_backend_has_no_imagemath_reference():
    source_root = Path(__file__).resolve().parents[1] / "src" / "aram_backend"
    accepted, message = assess_source_tree(source_root)
    assert accepted, message


def test_gate_rejects_a_top_level_dependency_list():
    accepted, message = assess_report([])
    assert not accepted
    assert "root is not an object" in message
