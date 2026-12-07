# A03d — Tabular persisted-period Word/PDF output

Verified base: source-data-cleanup @ a8b7d4db5f866a6ecd8e8a0c55ed3892e4275db0 (#175 MERGED). Session branch arena/094f314c-aram. M0/B1 implementation then fresh-checkout T1.

Allowed paths: backend/src/aram_backend/services/print_render.py; backend/tests/test_period_exports.py; backend/tests/test_tabular_print.py; this work order; PROJECT_STATUS.md; append-only docs/PROJECT_LOG.md.

Replace paragraph-style persisted-period statement output with real three-column tables (description, current, comparative). Reuse A03a/A03c presentation values/status/provenance, not new arithmetic. Explicit years, MR unit and persisted-build basis; preserve missing vs zero and unmatched prior rows. Word RTL table/paragraphs, repeated heading row; PDF actual table cells, reversed physical order for RTL, repeating headings, auto page breaks and bundled font. Legacy single-period payloads and note paragraphs remain compatible. No claim that this generic table is the owner's approved official per-pack print layout.

Tests inspect Word XML table cells/properties and actual PDF table inputs/output, distinct signed values and source references, missing/ambiguous/prior-only rows, long/multipage content, malformed mixed contracts, and offline generation. Update paragraph-specific assertions to table-specific assertions without weakening exact value/provenance checks. Run full backend coverage80/90, ruff/format, mypy, fresh-checkout T1 and actual-head CI before ADR-034 merge. No dependencies, sources, financial values, schema, tags or releases changed. Windows visual acceptance and official comparative reconciliation remain unverified. Rollback focused commit only.
