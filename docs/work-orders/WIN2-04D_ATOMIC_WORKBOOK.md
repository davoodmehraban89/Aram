# WIN2-04D — atomic retained workbook confirmation (next slice)

M0 base: accepted204 squash59b28e33a9b1af583026b3134c5858049ba39f92,
verdict7584208096. Fixed branch reconciledca76a81, exact default tree checked.
Architecture/role prompts unchanged.

Goal: one authoritative transaction for the complete validated workbook graph,
source provenance, stable UUID reservation, head and immutable replay receipt.
Never loop separately committed apply_change/capture calls. No financial default
runtime cutover is implied by an explicit retained draft workbook revision.

A1 observed constraints:
- reconstruct currently verifies editor_graph row ownership and mappings against
  the original captured legacy source. New formula rows/mappings cannot be added
  by merely replacing editor_graph; must explicitly support a complete retained
  workbook payload and validate its registry/ownership/bindings in reconstruction.
- note_engine explicit retained context similarly reads original source rows;
  tests must evaluate the new retained rows and keep old revisions unchanged.
- SourceStore is content-addressed, atomic/idempotent, no transaction with DB.
  Never remove a hash on rollback: another writer may already be registering it.
  Persist bytes before DB publication, verify hash on use; on DB failure no
  source receipt/head may be published. An unreachable immutable blob is recovery
  residue, NOT an imported/accepted source; document/test recovery explicitly.
- SourceDocument currently accepts four source kinds, none describes the whole
  multi-sheet workbook. Do not mislabel it ledger-only/mapping-only; add explicit
  workspace_workbook provenance if registering the complete file.

B1 allowed prospective paths: services/workspace_import.py; workspace_identity.py;
services/workspace_batch.py only serialization helpers if needed; workspace_preview.py
(reject obsolete single-note path after workbook confirmation); note_engine.py;
ingestion.py (source kind only); tests/test_workspace_import.py; this order;
PROJECT_STATUS.md; docs/PROJECT_LOG.md. Serialize shared writers after204.
No migration/new runtime dependency/source-data mutation/HTTP route yet.

B1 acceptance: authoritative server Snapshot adapter; selected company/year/status
checked inside same connection transaction with lock_capture BEFORE fresh read.
Actor/year/key/content-hash replay returns exact immutable prior receipt even if
head advanced; changed content under same key rejected. Recheck head/digest and
live read_source fingerprint, then replan server-side from original uploaded
bytes. Reserve all temp note/row/mapping IDs once, remap every parent/binding and
retain imported full raw ledger/source coordinates (keep does not replace it).
Commit all revision/head/identity/source metadata/receipt or none; flush late
failure must roll everything back. Default legacy financial data remains intact.
Explicit draft evaluation and historical reconstruction must use full retained
payload, not current source/mappings. External byte/source restore activation
remains a separate gate, not silently certified by DB fingerprint.

F1 read-only: later authenticated download/preview/confirm consumes this service;
no client graph or client binding is authority. D1: source hash/size/bytes and
failure recovery plus unsigned installer limitations; no packaging changes here.
T1 no fixes: fresh exacthead ownclone/venv, real SQLite+PostgreSQL fresh independent
connections, both race orders to committed fresh reads; stale source/head,
wrong company/year/status/actor, lost-response identical retry vs changed key,
late failure after IDs/source/revision flush, complete table/head/history/source
receipt snapshots; prior source bytes preserved. Full sameSHA CI/review required.
Expected output: focused PR with real command results and limitations, no importer
API, finalSetup or financial activation acceptance from this service alone.

Development checkpoint: authoritative read_import_snapshot adapter and4actual
SQLite/PG tests PASS8.37s; modulemypyPASS. Confirmation is NOT implemented or
exposed. Next implement whole-payload serialization/verification and locked apply
plus immutable replay receipt, then both race orders and late-failure tests.
No new PR or acceptance yet. First next command: git fetch origin source-data-cleanup;
verify base59b28e33a9b1af583026b3134c5858049ba39f92; inspect this order and
services/workspace_import.py before extending the same transaction boundary.

## Implemented candidate (supersedes adapter-only checkpoint)
confirm_workbook now locks before authoritative read/replan and atomically writes
stable note/row/mapping UUIDs, complete retained workbook payload, source metadata,
head and actor/year/content-hash receipt. Replacement raw ledger (all dimensions,
original physical rows, optional missing vs zero) is retained IN THE DRAFT
REVISION, NOT written over legacy LedgerBalance rows. Explicit retained evaluator
uses that version's exact integer-summed balances; legacy default runtime remains
unchanged. keep retains prior draft raw ledger/origin or original captured legacy
balances. Subsequent workbook import works from authoritative full payload.
Old single-note writer refuses rather than silently discard imported row/mapping
metadata. Source kind workspace_workbook accurately records the whole file.

48local SQLite/PG cases PASS56.08s/services49mypyPASS: both source/import commit
orders, two import connections stale vs same-key replay, source fingerprint,
wrong company/year/status/digest, exact>2^53 sum+local bindings+stable IDs,
history/reopen/second import, all-table late-receipt rollback then retry, source
store failure and invalid late operation, corrupted payload identity/parent/row/
binding/mapping/source checks. A test helper keyword collision (selected year vs
uploaded year_id) caused2harness failures, corrected then all48PASS; not a product
regression or accepted failed run. Full independent exactheadT1/CI/review pending.
No API/UI confirmation is exposed; no operational financial build cutover or
exclusive source-byte restore acceptance. Blob residue recovery boundary remains
explicit and tested, not a claim of filesystem rollback. No prompt architecture
or role changes. Next endpoint/download/preview binding is a later focused slice.
