# WIN2-04A — Unified versioned workbook continuation

Base: merged #198 `0a8b2a590e5a34435515c234a2a028340c4a7f26`.
Status: ACTIVE codec-only candidate at base #201 8b73e581aabc5138d84ced09f6b0daab0e0d78d2; no workbook importer acceptance yet.

## Accepted predecessor (do not repeat)

03H exact tested head a81c7d7aadef8142855896f9cd0fee7f3867dd6a accepted by
independent fresh-checkout T1 comment7551338299 and clean external review7551014475.
Backend1057PASS48skip/91.68%, focused actualSQLite+PG136PASS4skip,
frontend174PASS, realAPI+normalUI8PlaywrightPASS. All9same-headCI PASS.
Draft editor/history/stable formula destination and exact9007199254740998
verified; protected empty periods refuse capture without sidecar writes.
Squash #198 is not final product delivery or financial activation.

## Sequential roles and implementation slices

A1: reconcile ADR048 workbook proposal against accepted persisted graph and
command receipt boundaries. Existing Change applies one note command, not a
multi-sheet atomic transaction. Do NOT compose independently committed calls
into an allegedly atomic importer. Define complete typed row schema and batch
transaction boundary first. Preserve canonical data and all legacy snapshots.

B1 (codec, coordinated with F1): implement Guide/Period/Ledger/Notes/Mappings/FormulaRows parser+writer,
version/op/identity/revision metadata and Persian cell diagnostics. No workbook
Excel expressions/macros/external links; formula_logic is safe-grammar text.
Keep rial as integer strings and account codes as text. Blank, clearly synthetic,
and current exports share one contract and selected company/year scope.

B1: validated multi-operation preview, source fingerprint and actor-scoped
receipt; single outer transaction applies all note/row/mapping/source changes.
Default ledger keep, explicit replace registers a new retained source. Deletion
only explicit op+ID; omission never deletes. Retain/revalidate server bindings,
never trust imported binding metadata. All-or-nothing late failure, stale file,
lost-response retry and actualSQLite/PostgreSQL races are executable gates.

F1: authenticated normal-app downloads/upload/preview/confirm and Persian help,
including exact numbered before/after dependency explanations, stale reexport,
ledger retention, synthetic-data warning. Desktop and web share API/UI.

D1: defensive archive/XML/input handling, offline delivery/packaging, required CI.

T1: independent exact-head fresh checkout/venv, actual required CI and review;
malformed last row after valid rows leaves all tables/head/source receipts
unchanged. Cross-sheet identity/config/parent/formula binding preservation,
large rial and leading zeros roundtrip. Then normal-user empty company through
all downloads/import/editor/BS/IS/lineage/reopen, without route mocks.

## Remaining delivery gates

Seven #187 residuals need implementation-level evidence, not proposal closure.
Final versioned downloadable Setup must be built from merged SHA with verified
artifact bytes; test fresh Windows and BOTH exact delivered #188 and #192
upgrades preserving users/data/source/history. Physical customer VM/visual
limitations must remain explicit. Owner alone publishes tags/releases.
Financial activation stays CLOSED pending external byte attestation, exclusive
restore, versioned build/status adapters and other financial acceptance gates.

Next code inspection: services/workspace_identity.py snapshot payload,
services/workspace_editing.py transaction persistence, services/workspace_preview.py
graph adapter, services/ledger_onboarding.py existing source-store import path.
Implement typed workbook codec tests before exposing confirmation.

## Current focused codec slice
Allowed: services/workspace_workbook.py; tests/test_workspace_workbook.py;
docs/contracts/workspace_excel_v1.json; this order and CODEC_CHECKPOINT; status/log.
39localtestsPASS,92%focused codec coverage,46services mypyPASS. Exact text wire,
structural validation and Persian coordinates only. No DB/source mutation/API
importer/financial activation. Server semantic validation and one-transaction
confirmation/replay/SQLite+PG races remain mandatory next slices, NOT accepted
by a valid codec result. Limits32MiB compressed/256MiB expanded/250000rows are
wire limits, not representative large-ledger performance acceptance.
