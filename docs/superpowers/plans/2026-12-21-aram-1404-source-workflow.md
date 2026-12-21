# Execution plan — Aram 1404 source workflow

## Stage 1 — mapping intake (active PR #220)

- Parse the original Data sheet read-only; verify 497 rows, 18 columns and zero actual formulas.
- Add year-scoped preview, byte-preserving SourceDocument registration, append-only versions and idempotent receipts.
- Place the upload card before LedgerUpload; invalidate preview on file/year change.
- T1: parser, real workbook, API exact-file/replay tests, SQLite/PostgreSQL migration and frontend tests.
- Merge only after exact-head T1 and required CI pass.

## Stage 2 — ledger import and row resolution

- Derive the exact 1404 ledger columns from the checked-in source workbook.
- Import exact rial integers and all detail levels in one transaction with row lineage.
- Resolve using one confirmed mapping version; report missing and multi-match rows explicitly.
- Prove row counts, source sums, period isolation and no dropped rows.

## Stage 3 — partial reclassification

- Add an immutable, paired transfer overlay; never edit raw ledger rows.
- Test 1,000 → 700 + 300, invariant totals, over-transfer, replay and concurrency.
- Preserve actor, reason, source/destination and audit receipt.

## Stage 4 — Source export and financial UI

- Export the exact 26-column 1404 structure from the selected Source version.
- Bind draft notes, BS and IS to that version and expose amount-level lineage.
- Playwright: empty company → mapping → ledger → resolution → transfer → statements → export/open; include failure paths.

## Stage 5 — Windows Setup and final evidence

- Build from the accepted target SHA and publish artifact manifest.
- Test fresh install, upgrade and alternate path on Windows-installed app.
- Deliver ZIP/EXE link, EXE SHA-256, code SHA, version, Windows evidence and Persian install/recovery steps.

**Current checkpoint:** Stage 1 implementation is on PR #220. Do not begin Stage 2 until Stage 1 is merged and its exact-head checks are green.
