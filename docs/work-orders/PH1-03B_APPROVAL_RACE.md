# PH1-03b — Real API input/approval commit race

M0 recovery: live base source-data-cleanup0a8b2a590e5a34435515c234a2a028340c4a7f26;
no open PR; postmerge CI48304322289/48304322252/48304322374 successful.
Fixed session branch arena/094f314c-aram checkpoint978e7ddb35e6667316a945bbcaa9598ed0dedb50.

A1 scope: reproduce both commit orders through authenticated actual API using
independent SQLite/PostgreSQL connections, not a mocked approval result.
Control-clean synthetic attested year only. Source-first must retain committed
change, HTTP422 durable build_inputs_changed/statement versions and Draft in a
fresh session. Approval-first must retain Approved and reject subsequent input
write with stable protected-period response and no partial row. Pause winner
before commit; launch loser while transaction remains open, release winner;
assert results after both requests complete and audit chain in fresh session.
#184 freshness and #197 seal are related but NOT substitutes for this test.

B1 allowed: services/approval.py; new approval serialization module; db_triggers.py;
models.py (typed protected-year error only); main.py (narrow error handler only);
additive trigger migration; test_approval_race.py; test_schema_r4.py head constant;
.github/workflows/backend-ci.yml actualPG focused command; status/log/this order.
Serialize approval before controls/freshness and hold through commit. Participating
DB year-owned input writes must share barrier, rejecting approved/locked writes
without relying on stale preflush ORM reads. Preserve source/captured statements,
controls, fixture exclusion, durable refusals and #197 source seal.
No frontend, financial source, canonical workbook, pack, dependency or release edit.

F1 independent work: WIN2-04A contract/codec tests can proceed in disjoint files;
shared persistence/API changes serialized until this focused PR accepted.
D1: exact-head CI includes both actual database engines and migration roundtrip.
T1: own fresh checkout/venv, diff/body audit, full backend80/domain90, actualDB
race tests incl commit/fresh reread, existing controls/freshness/seal regressions,
CI on exact head and independent review before ADR034 squash.
Rollback: revert focused code only after preserving audit/source; migration
must not silently downgrade protection on a populated protected database.
Financial activation CLOSED. Raw source DB never written; test databases synthetic.

Checkpoint: work order opened; reproduction/implementation pending; no PASS claim.

Implementation candidate: approval acquires year-row version barrier before any
control/freshness read; additive DB input triggers share it (both old/new owner),
SQLite writer reservation; migration20 and narrow protected HTTP409. ADR053 records
tradeoffs. Allowed paths expanded to ADR053 and this approval_guard module, no
models change except typed ProtectedYearError. Baseline actualHTTP note race
2FAIL(sqlite/postgresql approval-first)2PASS source-first: input escaped checked
approval HTTP200. Local dedicated11PASS1PG-onlyskip21.28s; earlier combined
77PASS3dialectskip83.55s incl freshness/controls/seal/API/schema. Final new retained
ledger/build preservation assertions still require re-run. T1/CI pending.

Independent finding PH1-SOURCE-MIME-01: real PostgreSQL XLSX ledger upload fails
SourceFile.content_type varchar64 for the actual XLSX MIME string. Reproduced
DataError/StringDataRightTruncation in synthetic race setup; no financial source
edited. Affected path: PostgreSQL source registration for XLSX, not CSV. Race uses
real strict CSV upload to isolate concurrency; do not claim XLSX acceptance. Next
focused source-metadata migration/regression must widen safely and preserve data;
then unified workbook path must exercise actual XLSX on both engines.
