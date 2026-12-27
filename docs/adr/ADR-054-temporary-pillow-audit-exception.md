# ADR-054 — Temporary, self-removing Pillow audit exception

- Status: Accepted as a temporary CI-only risk control under ADR-047
- Date: 2026-12-26
- Scope: backend dependency audit only; no runtime behavior or dependency version change

## Context

The exact-base Backend CI runs for #221, #223 and #224 independently completed the
full test suite, Ruff, Mypy and SQLite/PostgreSQL migration jobs, but the dependency
audit failed on one newly published advisory: Pillow 13.0.0,
CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9. The GitHub-reviewed advisory currently lists
all versions through 13.0.0 as affected and no patched version. The scheduled
Pillow 13.1.0 release is January 2, 2027; as of this decision there is no released
PyPI version containing the fix.

The flaw is specifically in ImageMath integer division/modulo for a mode-I image
holding INT32_MIN when the divisor is -1. The repository code search returned no
`ImageMath`, `PIL.ImageMath`, or `from PIL import` usage. Pillow is present as
a transitive dependency of the PDF stack; the current Aram code does not invoke
the vulnerable ImageMath API. This is a limited, documented residual dependency
risk, not a claim that Pillow 13.0.0 is patched.

## Upstream references

- [GitHub-reviewed Pillow advisory GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) — affected through 13.0.0; no patched version currently listed.
- [Pillow 13.1.0 release schedule](https://github.com/python-pillow/Pillow/issues/10276) — scheduled for January 2, 2027.
- [fpdf2 on PyPI](https://pypi.org/project/fpdf2/) — documents Pillow as a dependency for image support.

## Decision

Keep the dependency audit active, with a temporary and exact exception implemented
by `backend/scripts/check_pip_audit.py`:

- Run installed-environment `pip-audit --format json` on every Backend CI run.
  Do not use `--strict` in this wrapper: strict mode exits before emitting the
  JSON report for skipped dependencies, preventing structured fail-closed
  inspection of their `skip_reason` records.
- Scan every Python module under `backend/src/aram_backend` and fail if an `ImageMath` reference is introduced while this exception is active.
- Parse pip-audit's JSON envelope (`dependencies` and `fixes`). Require every
  resolved dependency to have a name, version and vulnerability list. Permit at
  most one skipped record for the local `aram-backend` project, only when its
  normalized name and exact skip reason match the name/version in
  `backend/pyproject.toml`; reject every other or duplicate `skip_reason`
  record. This local project is not a third-party PyPI dependency.
- Reject any non-empty `fixes` array because this invocation does not use
  `--fix`.
- Accept only one finding: package `pillow`, exact version `13.0.0`, exact
  vulnerability `CVE-2026-137940`, and an explicitly empty `fix_versions` list.
- Fail closed for any other vulnerability, multiple findings, any other or
  duplicate skipped dependency, malformed dependency records, unexpected fix
  actions, malformed output, a
  changed Pillow version, a reported fix version, an audit execution/network
  failure, or disappearance of the advisory.
- When the advisory disappears or a fix is published, the CI gate intentionally
  fails and requires removing this script/exception, upgrading Pillow to the
  fixed release, and restoring the plain `pip-audit --progress-spinner off` gate
  in the same focused PR.

This exception does not permit ImageMath use on untrusted images. Do not add such
usage. Do not suppress any other CVE, skip the audit, pin an older Pillow, or
introduce a runtime network dependency. No Pillow version or runtime dependency
is changed by this ADR.

## Verification

The gate has unit tests for the exact accepted finding, stale advisory, published
fix version, changed package version, unrelated/second vulnerabilities, the
exact local-project skip allow-list (including wrong-version, duplicate and
unrelated skips), unexpected fix actions, malformed dependency records/output,
and the runtime ImageMath source guard. The full Backend CI still runs tests/coverage, Ruff, Mypy and
both migration dialects. The exception itself is re-evaluated from pip-audit's
live JSON output on every run.

## Removal condition

Remove this ADR's temporary implementation as soon as pip-audit reports a fixed
Pillow release or no longer reports CVE-2026-137940. Upgrade to the first
upstream-patched release, rerun the complete CI matrix, and restore the ordinary
unfiltered audit command. The exception must not be carried into a final release
without a fresh security review.
