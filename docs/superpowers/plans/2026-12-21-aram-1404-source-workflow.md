# Aram 1404 Source Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Each delivery stage is a separate focused PR and must pass its own tests before the next dependent stage begins.

**Goal:** Implement a five-stage, versioned 1404 source workflow from original mapping upload through exact ledger resolution, partial classification transfer, Source export/draft statements and Windows Setup.

**Architecture:** Additive mapping-source and transfer persistence preserve immutable source bytes and raw ledger rows. A resolver uses the 1404 mapping dimensions explicitly; derived Source export and financial drafts carry source/mapping/import/transfer lineage. Existing APIs and UI are extended rather than replacing legacy import contracts.

**Tech Stack:** FastAPI, SQLAlchemy/Alembic, openpyxl read-only/write-only, SQLite/PostgreSQL, React/TypeScript, Playwright, GitHub Actions Windows runner, Inno Setup.

**Spec:** `docs/superpowers/specs/2026-12-21-aram-1404-source-workflow.md`

## Global Constraints

- Base starts at `f1018d8a53a30d5b30a89aa4683e24f8a9ab7b4c`; every later stage fetches the actual merged `source-data-cleanup` SHA.
- Only the 1404 workbook layouts are authoritative; comparative 1403 is the 1403 year partition in the 1404 Source file.
- Never edit existing `data/` or `samples/` files; hash every existing file in both trees before and after each stage.
- Preserve the original mapping workbook bytes; do not convert the user file.
- Money is exact rial; no float arithmetic or amount rounding in storage/transfer.
- No account/company/note constants in source code; pack policy only.
- Blank mapping dimensions are wildcards; populated dimensions must match; never rank ambiguous matches.
- Raw LedgerBalance rows and source workbook bytes are immutable.
- Every PR is focused (≤ ~1,500 non-test/generated changed lines), targets `source-data-cleanup`, has rollback instructions, and records actual test/CI evidence.
- Merge only after fresh-checkout T1 PASS and required CI green on that exact PR SHA (ADR-034).

## Review Focus

- Numeric Excel cells with leading-zero codes, Persian/Arabic digits, Arabic/Persian Yeh/Kaf, blank rows and formula-like text must round-trip without code loss or formula execution.
- A mapping rule with a populated T1/T4/cap-class discriminator must not match a ledger row with that dimension missing.
- Duplicate account/type rows and 8161 multi-note rows must remain ambiguous unless every supplied discriminator uniquely resolves them.
- Two-year source imports must keep the physical row identity and exact year partition, without double-importing 1403.
- Transfers at the exact remaining balance, negative signed balances, retries, and concurrent requests must preserve the total and raw source.
- Source export must preserve all 26 headers in order, not duplicate raw debit/credit/closing, and keep source-row lineage after split rows.
- An absent/invalid pack, unresolved account or missing note section must block only the affected draft output; it must not fabricate a zero or statement assignment.
- Windows install path changes and upgrades must preserve the existing user database and source files.

---

### Stage 1: Original mapping workbook intake

**Files:**
- Create: `backend/src/aram_backend/mapping_source_parser.py`
- Create: `backend/src/aram_backend/services/mapping_source.py`
- Create: Alembic migration adding immutable mapping-source versions, parsed rows, preview authorization and idempotent confirmation receipts.
- Modify: `backend/src/aram_backend/models.py`, `backend/src/aram_backend/statement_api.py`, `frontend/src/api/client.ts`, `frontend/src/api/types.ts`, `frontend/src/App.tsx`.
- Create: `frontend/src/components/MappingSourceUpload.tsx`.
- Test: `backend/tests/test_mapping_source_parser.py`, `backend/tests/test_mapping_source_api.py`, `frontend/src/components/MappingSourceUpload.test.tsx`.

**Interfaces:**
- `parse_mapping_source_1404(content: bytes) -> MappingSourceWorkbook` reads only sheet `Data`, preserves physical source row and all original column values, and treats formula-like keys as text.
- `preview_mapping_source(session, year_id, actor_id, filename, content) -> MappingPreview` returns preview_id, source SHA-256, row counts, duplicate/conflict diagnostics and errors with exact sheet/row/column.
- `confirm_mapping_source(session, year_id, actor_id, preview_id, file_sha256, request_key) -> MappingReceipt` confirms only the exact preview and returns the same receipt on idempotent replay.
- Add authenticated endpoints `POST /years/{year_id}/mapping-source/preview`, `POST /years/{year_id}/mapping-source/confirm`, and `GET /years/{year_id}/mapping-source/versions`.

- [ ] Write parser tests for exact Data sheet, 497 nonblank source rows, 12 original columns, no actual formula cells, text formula keys, source-row preservation, Unicode/code normalization, invalid workbook and row-specific errors.
- [ ] Run `cd backend && PYTHONPATH=src pytest -o addopts='' -q tests/test_mapping_source_parser.py`; expected: failures because parser is not implemented.
- [ ] Implement the read-only parser and versioned persistence; retain original bytes in SourceStore.
- [ ] Write API tests for preview without mapping writes, confirmation tied to exact preview/hash/actor/year, wrong-file rejection, expiry, version increment, and replay returning the same receipt without a second version.
- [ ] Run focused API tests and SQLite/PostgreSQL migration round-trip; expected: all new cases pass and legacy mapping endpoints remain unchanged.
- [ ] Add the normal UI upload/preview/confirm before LedgerUpload. Clear preview on file or year change; show row/column diagnostics and source hash.
- [ ] Run focused frontend tests, lint, typecheck, build, backend full suite, diff check and protected-data hash manifest.
- [ ] Commit and open PR 1. Fresh-checkout T1 re-runs exact tests and checks; merge only on PASS + same-head CI.

### Stage 2: Full 1404 ledger import and row mapping

**Files:**
- Create: `backend/src/aram_backend/services/source_mapping_resolution.py`.
- Modify: `backend/src/aram_backend/ledger_parser.py`, `backend/src/aram_backend/models.py`, `backend/src/aram_backend/services/ledger_import.py`, `backend/src/aram_backend/statement_api.py`, frontend API/types/App.
- Create: `frontend/src/components/SourceRowSearch.tsx`.
- Test: `backend/tests/test_source_mapping_resolution.py`, `backend/tests/test_1404_source_import.py`, `frontend/src/components/SourceRowSearch.test.tsx`.

**Interfaces:**
- `resolve_mapping(record: LedgerRecord, rules: Sequence[MappingSourceRow]) -> MappingResolution` returns Mapped, Unresolved, Unmapped or Ambiguous plus all candidate mapping source rows.
- `import_source_1404(session, company_id, content, filename, mapping_version_id) -> ImportCoverage` partitions the 1404 Source workbook by its `year` column, stores raw rows separately by year and marks the 1403 source snapshot comparative.
- `search_source_rows(session, year_id, query, status, page, page_size) -> SourceRowPage` returns exact rial amounts, hierarchy fields, physical source row, resolution status and candidate mappings.

- [ ] Write tests for account+case-normalized type, exact T1/T4/cap-class, wildcard blanks, missing populated dimensions, multi-match ambiguity and no-match Unmapped.
- [ ] Run the focused resolver tests red.
- [ ] Extend the 1404 parser to retain the source cap-class field and all required 4 detail levels; do not require T5.
- [ ] Write a full-volume test using only `data/source_ledgers/source_1404.xlsx`; expected partitions are 131,282 rows for 1404 and 121,616 for 1403, with each physical source row imported once in its own period.
- [ ] Implement year-partitioned import with exact-rial persistence, one raw row per source row, comparative role on the 1403 import snapshot and no mutation of previous import versions.
- [ ] Add searchable UI for mapped/unmapped/ambiguous/unresolved rows and explicit row/candidate details.
- [ ] Run full backend suite, SQLite/PostgreSQL migration tests, actual 1404 full-volume import/coverage command, frontend checks and protected-data hashes.
- [ ] Commit and open PR 2 against the newly merged source-data-cleanup SHA; fresh T1 + same-head CI before merge.

### Stage 3: Partial classification transfer

**Files:**
- Create: `backend/src/aram_backend/services/classification_transfer.py`.
- Create: Alembic migration for immutable transfer header + paired legs + request idempotency.
- Modify: `backend/src/aram_backend/models.py`, `backend/src/aram_backend/statement_api.py`, frontend API/types.
- Create: `frontend/src/components/ClassificationTransferPanel.tsx`.
- Test: `backend/tests/test_classification_transfer.py`, `frontend/src/components/ClassificationTransferPanel.test.tsx`.

**Interfaces:**
- `create_classification_transfer(session, year_id, source_row_id, source_mapping_row_id, destination_mapping_row_id, amount_rial, reason, request_key, actor_id) -> TransferReceipt`.
- `available_classification_balance(session, source_row_id) -> Decimal` returns the signed remaining statement balance after prior transfer legs.
- The service creates exactly two immutable legs: source delta `-signed_amount` and destination delta `+signed_amount`.

- [ ] Write the 1,000 rial regression: source 700, destination 300, total 1,000, raw LedgerBalance unchanged.
- [ ] Write overspend, zero/negative request, unresolved destination, duplicate request-key replay, and concurrent two-request tests; run red.
- [ ] Implement row locking/transactional availability checks and unique request-key constraint for SQLite/PostgreSQL.
- [ ] Verify two simultaneous 600-rial transfers against a 1,000-rial source yield one success and one rejection, never a negative remainder.
- [ ] Add UI confirmation showing source, destination, amount, reason and the two resulting legs.
- [ ] Run full backend/frontend checks, both database dialects, protected-data hashes and fresh T1.
- [ ] Commit/open PR 3 against the live target SHA; merge only after same-head T1/CI.

### Stage 4: Source export, draft statements and real UI journey

**Files:**
- Create: `backend/src/aram_backend/services/source_export.py`.
- Create: Alembic migration for versioned Source export and output-row lineage.
- Modify: `backend/src/aram_backend/services/statement_build.py`, `backend/src/aram_backend/services/statement_compare.py`, `backend/src/aram_backend/statement_api.py`, `frontend/src/components/StatementView.tsx`, frontend API/types/App.
- Create: `frontend/src/components/SourceExport.tsx`, `frontend/e2e/source-workflow.spec.ts`.
- Test: `backend/tests/test_source_export.py`, `backend/tests/test_statement_source_binding.py`.

**Interfaces:**
- `export_source_workbook(session, year_id, import_version, mapping_version_id, transfer_revision) -> SourceExportArtifact` creates a derived workbook from the immutable original; sheet `Source` keeps exactly 26 columns in the original 1404 order.
- `build_statements_for_source(session, year_id, source_export_version_id) -> BuildResult` builds Draft BS/IS from the same import/mapping/transfer snapshot and captures those version identifiers in the build manifest.
- Drill-down exposes original source file hash, sheet, physical source row, mapping row/version, transfer legs and exact rial amount.

- [ ] Write tests for exact 26-column header order, original file immutability, 700/300 split in `مانده صورت مالی`, zero duplicated raw debit/credit/closing on derived rows, formula-row range handling and output-row→source-row provenance; run red.
- [ ] Implement streaming Source export from stored original bytes, preserving row 2 header and all 26 columns. Do not edit the uploaded workbook or LedgerBalance.
- [ ] Add version binding to Source export and statement build manifest; reject stale/mixed source, mapping or transfer revisions.
- [ ] Use only a verified 1404 pack/source basis for note statement/section/formula configuration. If a valid pack cannot support a row, keep it unresolved and show the blocker; do not infer a statement section or formula.
- [ ] Add normal UI Source download, notes/BS/IS Draft build and exact amount drill-down.
- [ ] Add Playwright happy/error journey from empty company → mapping upload → ledger import → mapping search → partial transfer → draft reports → Source download → open/read workbook. Verify UI state after error and retry.
- [ ] Run full backend/frontend/Playwright checks, actual 1404 integration and protected-data hashes; independent T1 on fresh checkout.
- [ ] Commit/open PR 4; same-head CI + T1 before merge.

### Stage 5: Windows Setup.exe

**Files:**
- Modify: `packaging/build_desktop.py`, `packaging/trial.iss` or create production `packaging/setup.iss`, `.github/workflows/windows-trial.yml`, `packaging/windows_trial_test.py`, `packaging/windows_upgrade_test.py`.
- Create: `packaging/source_workflow_windows_test.py` and tests for installer manifest/provenance if needed.

**Interfaces:**
- Build output is `Setup.exe` and a manifest containing source SHA, artifact name, version and EXE SHA-256.
- Windows T1 verifies fresh install, in-place upgrade of the exact prior delivered installer, custom install path, first launch, database retention and source/mapping/transfer versions.

- [ ] Write Windows test assertions for fresh install, custom path and in-place upgrade preserving user/company/year/source/mapping/transfer/statement data; run on the Windows runner red.
- [ ] Implement Setup packaging using the existing offline desktop entry point and preserve user data outside the application install directory.
- [ ] Run Windows build and independent install/upgrade/path T1 jobs on the exact PR SHA.
- [ ] Download the actual artifact, verify EXE SHA-256 and manifest source SHA; provide artifact URL, EXE name, version and Windows logs.
- [ ] Open PR 5; merge only after T1 PASS and required CI on the same SHA. Do not create a release/tag without owner authority.

## Final review and delivery

- Re-fetch the live target and every PR head; inspect exact changed-file lists and diffs.
- Re-run all stage acceptance commands in a fresh checkout. If no separate subagent is available, record that T1 was performed sequentially by the same agent in a fresh runner/checkout; do not misrepresent it as a different human reviewer.
- Perform a separate whole-branch review using the Superpowers code-reviewer checklist.
- Confirm all existing `data/` and `samples/` file hashes are unchanged after each stage.
- Report PR URLs, base/head/merge SHAs, CI/T1 URLs, exact test summaries, 1404 row counts and mapping coverage, transfer proof, Source workbook column proof, Windows artifact URL and EXE SHA-256, and remaining financial evidence/pack blockers.
- Technical readiness, period-specific financial acceptance and official release status are three separate outcomes.
