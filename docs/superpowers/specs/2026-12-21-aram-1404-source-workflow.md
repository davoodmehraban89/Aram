# Aram 1404 Source Workflow — Design

**Status:** implementation brief derived from the owner's five-stage request  
**Verified base:** `source-data-cleanup@f1018d8a53a30d5b30a89aa4683e24f8a9ab7b4c`  
**Scope:** 1404 source workbook structure only; the 1403 comparative partition may be read only from the same `source_1404.xlsx` upload.

## Authority and rulings

1. The latest owner message supersedes the older attached WO-A prompt's stop-after-A/B/C instruction and its no-T1 clause. The current five stages, continuous execution and independent T1 requirement govern. The attachment remains the source for 1404 mapping/ledger facts, pack policy and source immutability.
2. Use `data/mappings/mapping_1404.xlsx`, sheet `Data`, as the mapping source. Keep its original bytes; do not convert the uploaded workbook to a different template before parsing or storing it.
3. Use `data/source_ledgers/source_1404.xlsx`, sheet `Source`, as the only ledger layout. It has 26 columns, row 2 headers and data from row 3. Its year column contains both 1403 and 1404; do not read `source_1403.xlsx` to populate the comparative period.
4. Mapping match key is account code + normalized entry type, refined by each supplied T1/T4/cap-class discriminator. A blank mapping discriminator is a wildcard; a populated discriminator must match a populated ledger value exactly. No ranking or guessed precedence. Zero matches are Unmapped; multiple matches are Ambiguous.
5. Formula-looking mapping columns are plain text keys, not executable Excel formulas. Preserve them as text and never evaluate them.
6. Policy dispositions are data in `packs/mapping_cleanup_policy.json`, not source-code constants. `Unresolved` rows, including account 8501 and placeholder rows of 8161, remain visible and are never zeroed or silently omitted. Pair dispositions are permitted only where the 1404 workbook's own 1403/1404 year partitions prove zero-net.
7. Raw ledger rows and canonical source files are immutable. Reclassification is a separate, versioned pair of classification legs. A derived Source workbook may split `مانده صورت مالی`, but must not mutate the uploaded workbook or stored raw ledger amounts.
8. The 1403 partition is marked comparative on its source-import snapshot, not globally on the fiscal-year entity; the same fiscal year may be current in another workflow.
9. Technical integration, Windows artifact verification and financial acceptance are separate decisions. No financial approval is inferred from CI or a successful draft build.

## Chosen architecture

Use additive, versioned records for the original mapping source and its parsed rows. A preview is bound to the exact source SHA-256, company/year, authenticated actor and preview identifier. Confirmation uses a request key and returns the same receipt on replay. The source bytes are stored content-addressably; parsing uses read-only streaming from the original Data sheet.

The ledger importer stores one immutable row per physical Source row, preserving exact rial values and physical source row. A separate resolver attaches the selected mapping version and returns Mapped, Unresolved, Unmapped or Ambiguous with all candidate source mapping row numbers. Search is over persisted imported rows and their resolution evidence.

Classification transfers are immutable, versioned paired legs against one source row and two mapping destinations. The transfer transaction locks the source row, recomputes available balance, enforces amount <= remaining source amount, and uses an idempotency key. It never updates LedgerBalance.

Source export is generated from the stored original workbook, keeps the Source sheet's 26 columns in the original order, and applies the transfer only to the derived statement-balance classification. Split-line provenance is stored separately so each exported row can be traced to the original source row and transfer. The notes/BS/IS draft and drill-down bind to the same source document, import version, mapping version, transfer revision and export hash.

## Five delivery stages

1. **Mapping source intake:** original Data-sheet upload before ledger, row/cell diagnostics, exact-file preview/confirm, content hash, idempotent receipt and immutable mapping versions.
2. **Ledger import and resolution:** 1404 Source parser, year partitioning, 1403 comparative marking, full-volume row counts, exact-rial persistence, multi-dimensional matching and searchable per-row evidence.
3. **Partial classification transfer:** paired source/destination legs, 1000 → 700 + 300 proof, stable total, immutable raw ledger, overspend/idempotency/concurrency tests.
4. **Source export and draft reports:** same 26 columns/order, source-version binding, notes/BS/IS drafts, traceable amounts, real Playwright happy/error path from empty company through opening the exported XLSX.
5. **Windows Setup:** Setup.exe from the accepted code SHA, fresh install, in-place upgrade and custom install path on the installed app; publish artifact URL and EXE SHA-256.

## Explicit non-goals

- No changes to existing files under `data/` or `samples/`; new derived outputs may be added only where allowed by the owner order.
- No use of the 1403 ledger workbook as an alternate layout or source.
- No automatic note/section assignment where the 1404 source or a valid pack does not provide evidence.
- No mutation of raw ledger balances, source bytes, official statements or mapping source workbooks.
- No official financial approval, signed release or publication claim from technical evidence alone.

## Verification and integration

Each stage is a focused PR against the then-live `source-data-cleanup` SHA. Run tests red before implementation and green after. A fresh-checkout T1 pass and all required CI checks must be green on the exact PR head before squash integration under ADR-034. Verify the merged SHA and post-merge checks. The Windows artifact must identify the exact source SHA and its own SHA-256. Keep unresolved accounting evidence open.
