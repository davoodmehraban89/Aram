# Execution plan — 1404 source workflow

## Stage 1 — mapping intake (PR #220)
Parse original Data (497 rows, 18 stored columns, zero actual formulas), preserve exact bytes, provide row diagnostics, preview/version/replay, and place intake before ledger. Fresh T1: real workbook, API, migration, protected hashes and UI checks.

## Stage 2A — parser and mapping resolution (Draft PR #221)
Derive the original 1404 workbook layout without writing financial rows. Preserve physical sheet/row coordinates, all 26 core columns, exact rial values, formula/cache status and extension diagnostics. Resolve only against the confirmed mapping version; incomplete/unmatched/ambiguous rows remain non-allocating. Fresh-checkout parser T1 and exact-head CI are required.

## Stage 2B — durable persistence (sequential PR after 2A)
Add Alembic schema/migrations, immutable source versions and receipts, raw-row persistence, exact-rial transaction boundaries, idempotent replay, PostgreSQL concurrency and workspace/DB guards. Reconcile all 131,229 valid 1404 rows and independently derived signed-rial totals on SQLite and PostgreSQL.

## Stage 2C — authenticated API and normal UI (sequential PR after 2B)
Add authenticated upload, preview, confirmation, history, searchable source-row browser and the normal Persian UI flow. Prove role/scope/file/hash/replay/failure behavior and installed-app integration. Keep the 1404 source workflow in Draft until all three slices pass exact-head T1 and CI.

## Stage 3 — partial transfer
Paired immutable overlay; test 1,000 → 700 + 300, totals/raw balance unchanged, over-transfer, replay and concurrency.

## Stage 4 — Source and statements
Export the exact 26-column structure; bind draft notes/BS/IS to Source version. Playwright the complete normal UI, amount trace, export/open and failure paths.

## Stage 5 — Windows Setup
Build from accepted SHA; test fresh, upgrade and alternate path on installed app. Deliver artifact URL, EXE SHA-256, code SHA, version and Persian install/recovery steps.

**Checkpoint (2026-12-26):** Stage 1 merged at `0d03ae6551733a35e4ec92772954fc306e0897f8`. The original combined Stage 2 candidate is preserved at `1ea1ad27b6695caa955d21226f3b18e235741f63` on backup branch `codex/aram-1404-stage2-full-1ea1ad`. Its fresh T1/full-volume evidence: 1404 131,282 read / 131,229 valid / 53 rejected; 1403 comparative 121,616 / 121,576 / 40; 1404 mapping 131,057 matched / 103 incomplete / 69 unmatched / 0 ambiguous; all 131,229 valid rows persisted and exact signed-rial totals matched. PostgreSQL exact-rial/replay/concurrency, SQLite/PostgreSQL migrations, frontend 218 unit + 8 E2E and Windows fresh-install/upgrade T1 passed on that preserved candidate. Backend CI failed only at `pip-audit` for transitive Pillow 13.0.0 / CVE-2026-137940; GitHub Advisory currently lists no patched PyPI version. No exception or suppression is claimed.

The combined candidate exceeded the ~1,500 non-test-line guideline (+2,748). It is now split into sequential PRs: 2A parser/resolution [#221](https://github.com/davoodmehraban89/Aram/pull/221), implementation commit `fdc8212971b72e5218f6b2c500e62fe59cbac2c4`, +1,022/-30 across fourteen files and +558 non-test lines; 2B persistence; 2C authenticated API/UI. Only 2A is currently open; first re-scoped mapping intake exposed stale test headers and blocking treatment of non-blocking #N/A warnings. Those were fixed in `fdc8212971b72e5218f6b2c500e62fe59cbac2c4`; exact-head T1/CI rerun remains pending. Stage 3 partial transfer is blocked on acceptance of all Stage 2 slices. Trial installer is unsigned; physical offline customer VM NOT TESTED. Financial acceptance remains open.