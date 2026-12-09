# ADR-051: Explicit opt-in legacy source seal before runtime cutover

Status: ACCEPTED bounded source refusal — PR197, tested91ddfa3,
squashc4f37e8d3b5bfa14fc436910b2dba1a308ef955d; verdict7548381243.
Financial/default runtime activation and remaining gates below are NOT accepted.

## Context

Accepted196 protects transactional draft sidecars but allows subsequent legacy
source drift. Neither optimistic digests nor route-only callbacks protect all
raw SQL writers. Captures must not unexpectedly freeze a user's financial year.

## Decision

Introduce a distinct immutable, explicit internal source seal at a verified
retained head. No automatic activation or public route. Under source/head locks,
validate Draft status, actor, revision, digest and live source epoch; append a
seal referencing retained history. All legacy financial source write families,
including builds and status transitions, subsequently refuse at DB level.
Draft sidecar commands still append history. No privileged user-input bypass.

Inspect OLD and NEW ownership and duplicate-key incumbent rows for SQLite
REPLACE. Include indirectly owned rows and shared company/source metadata.
PostgreSQL TRUNCATE needs statement guards, not just row triggers.

PostgreSQL row triggers acquire a shared singleton barrier lock before checking
seals; seal insert advances that barrier. Thus old REPEATABLE READ snapshots
raise serialization failure rather than invisibly bypassing a later seal.
SQLite serializes writer intent. Broad source-table locks retain the predecessor
contract. Deadlocks with legacy writers may abort either transaction; full retry
must use a fresh transaction. No lost-update success is promised after abort.

Source registration acquires writer/sealer exclusion before SourceStore.put.
Known-sealed requests write no bytes. Late DB rollback retains unreferenced
immutable CAS bytes; deleting them could destroy shared content. Identical retry
reuses the hash/path. Garbage collection requires separate proven reachability
policy; this ADR does not implement externally atomic command receipts.

## Consequences and remaining gates

All legacy build/approve/reopen adapters deliberately refuse a sealed year;
versioned replacements are required before normal-app use. Ordinary captures
remain nonsealing. No financial cutover, row editor, unified workbook or normal
NotesManager acceptance. External pack/source-byte attestation and exclusive
restore coordination remain open; existing restore already refuses DB overwrite
and nonempty store. Populated seal downgrade refuses; use verified backup.

DB-owner DDL privileges are trusted, as for existing audit/immutability guards.
Adding a source table requires an explicit ownership predicate and tests.
SQLite/PostgreSQL source/table/race tests, fresh exact-head full T1, external
review and actual-head CI are mandatory before acceptance.
