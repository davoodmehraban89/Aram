# Execution plan — 1404 source workflow

## Stage 1 — mapping intake (PR #220)
- Read original Data sheet; prove 497 rows, 18 columns, zero formulas.
- Add exact-byte storage, row-preserving parser, preview, versions and replay-safe confirmation.
- Put normal-app upload before LedgerUpload; clear stale preview on file/year changes.
- T1: real workbook, parser/API, exact bytes, diagnostics, replay, migration and protected hashes.

## Stage 2 — ledger import
- Derive only the 1404 workbook layout; import all detail levels and exact rial amounts atomically.
- Resolve through the confirmed mapping version; expose missing/ambiguous rows and source lineage.
- Prove counts, sums, no dropped rows and period isolation.

## Stage 3 — partial transfer
- Add paired immutable overlay; test 1,000 → 700 + 300, totals, over-transfer, replay and concurrent requests.

## Stage 4 — Source and statements
- Export the exact 26-column structure; bind draft notes/BS/IS to Source version.
- Playwright the complete normal UI, amount trace, export/open and failure paths.

## Stage 5 — Windows Setup
- Build from accepted SHA; test fresh, upgrade and alternate path on installed app.
- Deliver artifact URL, EXE SHA-256, code SHA, version and Persian install/recovery steps.

**Checkpoint:** Stage 1 is active on PR #220. Do not start Stage 2 before Stage 1 merge and exact-head gates.
