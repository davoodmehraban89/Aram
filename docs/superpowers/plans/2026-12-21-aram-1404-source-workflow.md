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

**Checkpoint (2026-12-29):** Stage 1 and Stage 2A accepted; Stage 2A #221 merged at `d5a153781d9cf7b5276ebf702a17e26aaf4b28bb`. Stage 2B #226 reconciled onto that base; prior integration candidate `ee20998ac95e92a9dfcd2e7774c34e1cc94464c6` passed all four workflows and exact-head Codex review. New head must pass fresh CI/T1. Stage 2C UI remains next. Historical evidence below is superseded by this checkpoint.

Stage 2A implementation commit `fdc8212971b72e5218f6b2c500e62fe59cbac2c4`; exact code-test head `2bed8cc436ebfea25f9c77ca4cf29f2db478fd71`. Parser T1 passed (1404 131,282 / 131,229 / 53; 1403 121,616 / 121,576 / 40); mapping intake T1 16 passed / 6 skipped; backend 1,314 passed / 108 skipped / 2 deselected, 91.37% total and 97% domain coverage; Ruff/Mypy, SQLite/PostgreSQL migration round-trips, Repo Hygiene and Windows fresh-install/upgrade T1 passed. Backend CI failed only at `pip-audit` for transitive Pillow 13.0.0 / CVE-2026-137940; GitHub Advisory lists no patched PyPI release. No audit suppression or risk exception is claimed. The latest PR head is a docs-only checkpoint; exact-head status is linked in PR #221.

Stage 2B is prepared on `codex/aram-1404-stage2-persistence-prep` / `19cf0fc63f9cdaff554a777e6f67efe3c781b3fd`, based on code-test parent `088fadd5ca41aebc7129324479abab6022c34be2`; it will be rebased after 2A acceptance. Stage 2C UI review must show note number/title/subnote title separately, name incomplete mapping in the acknowledgement, expose skipped and mapping-status counts in history, and label capped diagnostics as truncated. Stage 3 partial transfer remains blocked on acceptance of all Stage 2 slices. Exact code-test Windows trial artifact SHA-256 `5397df17b046c78859aedd1f243be726d0bfea7ecf6066ed08421eb9c5fe3af2`; unsigned; physical offline customer VM NOT TESTED. Financial acceptance remains open.