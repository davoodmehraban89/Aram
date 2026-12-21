# Execution plan — 1404 source workflow

## Stage 1 — mapping intake (PR #220)
Parse original Data (497 rows, 18 stored columns, zero actual formulas), preserve exact bytes, provide row diagnostics, preview/version/replay, and place intake before ledger. Fresh T1: real workbook, API, migration, protected hashes and UI checks.

## Stage 2 — ledger import
Derive only the 1404 workbook layout; import all hierarchy levels and exact rial amounts atomically. Resolve through the confirmed mapping version, expose missing/ambiguous rows and source lineage, prove counts, sums and period isolation.

## Stage 3 — partial transfer
Paired immutable overlay; test 1,000 → 700 + 300, totals/raw balance unchanged, over-transfer, replay and concurrency.

## Stage 4 — Source and statements
Export the exact 26-column structure; bind draft notes/BS/IS to Source version. Playwright the complete normal UI, amount trace, export/open and failure paths.

## Stage 5 — Windows Setup
Build from accepted SHA; test fresh, upgrade and alternate path on installed app. Deliver artifact URL, EXE SHA-256, code SHA, version and Persian install/recovery steps.

**Checkpoint:** Stage 1 merged at `0d03ae6551733a35e4ec92772954fc306e0897f8`; Stage 2 candidate reader and tests initiated. Next: verify original workbook counts, implement atomic persistence and confirmed mapping-version resolution, then searchable UI and full-volume T1.
