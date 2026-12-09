# Workspace cutover writer inventory — OPEN implementation gate

## Accepted bounded source refusal checkpoint197

Tested91ddfa3/squashc4f37e8, verdict197#7548381243: explicit internal seal
refuses legacy direct/indirect/shared metadata DML, ownership changes, SQLite
INSERT/UPDATE OR REPLACE incumbent conflicts, PG TRUNCATE and pre-seal RR
snapshots. `workspace_fence.OWNERS/TABLES` is the executable DB inventory;
`test_every_source_table_raw_dml_is_fenced` asserts every nonworkspace year-owned
financial table except append-only audit has an explicit decision. Source
preflight excludes seal before put; late rollback retains immutable CAS orphans.
ActualSQLite/PG+planner/ingestion/schema124PASS4dialect-specificskips, full
independent1051PASS42skip, all7exacthead CI+completed clean external review.

This does not activate normal financial runtime or make legacy builds/status
adapters versioned: they deliberately refuse sealed years. No public seal route.
External pack/source byte attestation and exclusive restore coordination remain
OPEN. The earlier inventory below is historical requirements, not a claim every
row has a versioned UI/API replacement. See ADR051 and WIN2-03G work order.


Inspected product source at accepted f08050b0f00e53dee1dc3657f0c05157d4519194 plus the read-only binding-probe candidate. This is a concrete starting inventory, NOT proof every writer is serialized, and NOT PH1-03b concurrency acceptance. A cutover PR must repeat the scan and make every relevant path use the same lock/token or explicitly refuse a cutover year. Snapshot-only reads and a new importer lock cannot protect against old writers.

| Family | Current entry points / implementation | Required before cutover |
|---|---|---|
| Root CRUD | statement_api.create_note/update_note/delete_note; NoteDefinition direct note_number/title/config mutation | Versioned stable entity/revision operations, lossless config merge; reject legacy writes for cutover year |
| Row CRUD | statement_api.create_note_row/update_note_row/delete_note_row; NoteRow direct row_order/formula mutation | Stable row entities, retained server bindings, dependency/deletion validation, immutable prior revisions |
| Mapping CRUD | statement_api.create_mapping/update_mapping/delete_mapping | Stable destination ID plus qualified parent membership validation and expected workspace revision |
| Legacy mapping import | statement_api.import_mappings → services/mapping_io.import_mappings_workbook (partial/tolerant) | Disable for cutover year or adapt to same atomic planner; no silent partial writes |
| Strict additive mapping import | statement_api.mapping_import_strict → services/mapping_onboarding.import_mappings_strict | Same write lock/token; additive-only validation is not all-writer concurrency |
| Carry-forward | statement_api.carry_forward → services/mapping_workflow.carry_forward_mappings | Lock destination and consistently snapshot source; preserve config and reconcile identities explicitly |
| Ledger/source import | statement_api.upload_ledger → ledger_parser, ledger_import, ingestion; SourceStore.put and SourceFile/SourceDocument registration | Same head/token, latest-import snapshot and staging/quarantine policy; DB rollback does not erase external staged bytes |
| Period/company creation | statement_api.create_company/create_year; desktop_demo.seed_demo | New empty workspace initialization only; no implicit initialization on reopening a legacy year; seed must not overwrite cutover state |
| Manual/control input | services/manual_input.create_manual_input/approve_manual_input/reject_manual_input/load_manual_input_fixtures (currently service-level, not an exposed admin CRUD route); model ManualInput and approval_freshness input digest | Same head lock or explicit cutover refusal; retain exact money/provenance and distinguish missing vs zero |
| Build/control/approval | statement_api.build/approve, services/statement_build, control_context, approval, approval_freshness | Build reads one consistent retained graph and ledger revision; same epoch or fail/retry; approval source-versus-config race remains separately PH1-03b |
| Lock/reopen | admin_api.lock/reopen/reopen_request/reopen_approve; services/reopen | Serialize status transition with apply/build and head changes, no stale authorisation/period state |
| Source annotations/config | SourceFile/SourceDocument/AccountVersion/LedgerBalance writes, pack import or future configuration adapters | Inventory service and raw-SQL paths; stable source provenance and token update for relevant financial mutations |
| Backup/restore | admin_api.backup_restore → services/backup restore; desktop startup migration/schema paths | Exclusive service shutdown/restore window; verify workspace version/head and reject older executable compatibility, not just API-session lock |
| CLI/seeding/direct ORM | tools/scripts using NoteDefinition/NoteRow/MappingRule, desktop_demo, migrations/backfill and test/demo adapters | Cutover guard must not exist only in HTTP handler. Inventory direct SQL/ORM; privileged migration mode must be explicit and scoped, not user-controlled bypass |
| Pilot workspace | pilot_api session CRUD/import/edit/build in pilot_store/pilot_editing/pilot_engine | Separate session JSON model, NOT the persisted year workspace. Never assume these locks cover the SQL financial year; explicit export/import bridge needed |

## Relevant current model-write sites

`services/desktop_demo.py` creates notes/mappings; `mapping_io.py`, `mapping_onboarding.py` and `mapping_workflow.py` create them; `statement_api.py` creates/updates/deletes notes, rows and mappings. `note_engine.py` resolves note(number,row) by latest note version and row() by local current order. `note_table_build.py`, `statement_build.py`, adjustment/restatement/pack paths also use note numbers as lookup keys and must be reconciled, not merely the disclosure formula evaluator. Lineage/presentation from earlier builds must remain unchanged.

## Required executable evidence (not yet supplied)

1. SQLite file-backed and PostgreSQL separate-connection tests: stale preview versus legacy note CRUD, row edit/delete/reorder, mapping creation/import/carry-forward, ledger/source/config update, build and status change. No lost update or mixed graph; lock held through commit, not only validation.
2. Concurrent confirms: exactly one revision wins; identical lost-response retry reuses receipt, differing replay rejects; wrong year and actor fail closed. Every mutation participates or returns explicit cutover refusal.
3. Direct ORM/SQL/CLI paths cannot bypass protection. Restores/old executables must not open an unsupported workspace silently. Source-store rollback/quarantine separate from DB transaction rollback.
4. Actual legacy-to-new persistence counts, every ID mapping and config/unknown-key equality; before/after engine totals and formulas, qualified subnote targets, immutable prior hierarchy/row order/build snapshots. The current read-only in-memory probe is NOT these migration/locking tests.

Until this evidence exists, numbering/activation/import cutover is not safe and must stay disabled. Independent catalog browsing/exports may continue without mutating a financial graph.
