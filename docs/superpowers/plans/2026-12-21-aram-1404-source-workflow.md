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

**Checkpoint (2026-12-26):** Stage 1 merged at `0d03ae6551733a35e4ec92772954fc306e0897f8`. Stage 2 is implemented in Draft [PR #221](https://github.com/davoodmehraban89/Aram/pull/221), exact head `576d8f1621effd2195d11ff2e8453c8bbbbd93b9`. Fresh full-volume T1: 1404 131,282 read / 131,229 valid / 53 rejected; 1403 comparative 121,616 / 121,576 / 40. 1404 mapping: 131,057 matched / 103 incomplete / 69 unmatched / 0 ambiguous; all 131,229 valid rows persisted and independent exact-rial totals matched SQLite. PostgreSQL exact-rial import/replay, both migration round-trips, frontend 218 unit + 8 E2E, mapping T1 16/6, Windows fresh-install and upgrade T1 all PASS. Backend tests 1,330 PASS / 111 skip / 3 deselected, coverage 91.01% / domain 97%; however `pip-audit` blocks on transitive Pillow 13.0.0 / CVE-2026-137940. Upstream patch is merged but 13.1.0 is scheduled 2027-01-02 and is not yet released. Aram has no direct PIL/ImageMath calls; no audit suppression or security exception is claimed. PR has 2,629 non-test additions (>~1,500 guideline), so remains Draft pending review-size resolution and the security gate. Trial installer is unsigned; physical offline customer VM NOT TESTED. Next: resolve PR reviewability and rerun audit once patched Pillow is published; only after Stage 2 T1 + all required CI gates pass may #221 merge. Stage 3 partial transfer is blocked on Stage 2 acceptance.
