# WIN2-03G — all-writer protection (OPEN)

## Recovery / accepted predecessor

PR196 accepted exact e8685522ba5c8bdaa78f9cb1a5a11b0935dfb5f6 and merged
2e5830ae3e2d5f9ed8e37caad6c65474ade6db6c. Fixed branch reconciled via
0acb5a97e881b715b580148784be1f612fc76f6f, identical tested tree.
Independent fresh checkout/venv: 1038 passed / 29 skipped, 577.08s,
91.89% overall, 97% domain; separately actual SQLite/PostgreSQL focused suite
96 passed / 1 syntax-specific skip, 43.29s. Frontend162 passed; lint/types/build
passed. Correct import path recorded from independent checkout. Verdict
https://github.com/davoodmehraban89/Aram/pull/196#issuecomment-7544942528.
All seven actual-head CI checks passed; external review7544721791 no major
issues. These results accept ONLY the predecessor's bounded draft sidecar.

## A1 integration decision to implement next

Do not activate the default engine or expose apply to NotesManager before
all-writer protection. Prefer explicit refusal for migrated years over silently
mirroring legacy writes into retained history. Protection must operate below
individual routes, include raw SQL, and serialize capture with writers on both
SQLite and PostgreSQL. Do not assume ORM callbacks cover bulk/raw writes.

## B1 database investigation / required contract

- Inventory each year-owned table and all ownership paths against
  `docs/analysis/WORKSPACE_WRITER_INVENTORY.md` and `read_source`.
- Decide explicit activation marker rather than accidentally treating every
  read-only capture as financial activation; document compatibility consequences.
- For protected years, legacy inserts/updates/deletes and ownership moves must
  refuse (both old and new year); editor sidecar append remains possible.
- PostgreSQL writer locks and capture locks must share a deterministic order;
  trigger-only snapshot checks are not proof of the capture/writer race.
- SQLite raw SQL + production foreign keys + BEGIN IMMEDIATE race coverage.
- Global accounts/pack/source-file provenance affecting multiple years require
  explicit protection, not just year_id checks.
- Retain original histories and test migration roundtrip/populated downgrade.

## F1/D1 external effects and presentation

Inspection after196: `ingestion.register_source_document` calls `store.put`
before database commit. A DB trigger refusal alone would leave external bytes.
Preflight must run before put, and final DB fencing must still reject races;
content-addressed orphan/retry policy must be explicit and tested. Do not delete
shared bytes on failed transactions. Existing `restore_backup` already refuses
an existing database or nonempty source store and requires app shutdown in its
contract; test these actual boundaries instead of describing it as unrestricted
overwrite. Runtime restore/capture coordination remains unproven.

Map only the specific refusal to a Persian conflict response; do not turn all
IntegrityError/DBAPIError exceptions into benign 409s or leak raw SQL.
Authenticated NotesManager/Excel integration follows, not part of196 acceptance.

## T1 acceptance required (NOT RUN for03G)

Fresh exact-head checkout + own venv/import path; full backend/frontend; real
SQLite/PostgreSQL races capture-first and writer-first; all listed writers incl
raw SQL and bulk ownership changes; unchanged source bytes/rows/history on
refusal; source-store late error/retry/conflicting replay; restore boundaries;
external exact-head review and all applicable actual-head CI. Focused PR under
roughly1500 non-generated lines. No owner executive gate, no final Setup claim.
