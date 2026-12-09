# WIN2-03C — Additive persisted identity/backfill, draft only

A1 live base2aa8c50c619bc678f8a20b614c54dec4115fab29 (#192), fixed branch arena/094f314c-aram at equivalent-tree f11f41d; no open PR. User's independent five-step delivery message is authoritative, no attachment required. Roles for this delivery: A1 architecture/integration, B1 DB/API, F1 financial/note/Excel contract correctness, D1 UI/packaging, T1 independent acceptance. One agent executes serially; T1 rederives in fresh checkout, no fixing during verification. No self-imposed overall deadline and no routine owner technical approval.

This focused slice persists real draft UUID identities per legacy note/row/mapping ID and append-only complete workspace revisions. Revision documents contain parent membership, order, full unknown-key configuration, original legacy revision metadata, frozen balances and stable formula bindings. One immutable identity registry plus immutable canonical full-graph revision records and a draft-only head is a deliberate storage representation (ADR049); no mutable parent/number on identity rows. A source fingerprint/retry preserves IDs and prior revisions; source changes append, not overwrite. Ambiguous print groups/unresolved/dynamic bindings/value errors have exact note/row/column diagnostics and block cutover of that year, not identity preservation or unrelated years. Source before/after values compared with actual legacy evaluator. No old financial table or source bytes rewritten. PG locks source tables during capture; SQLite reserves writer before reads, fresh service-owned transaction only. These capture locks are NOT the phase2 all-writer/token/cutover implementation.

Allowed B1/F1 paths: models.py (3 additive tables); new migration17; db_triggers.py + new workspace_guards.py; services/workspace_identity.py and legacy_identity_probe.py; domain/formula_bindings.py (validated persistence codec); new focused tests and schema-head expectation; backend-ci.yml actual PostgreSQL/SQLite data-bearing tests; docs/adr/ADR049 draft storage decision, status/log/this order. D1 current-schema installed regression is existing CI only; no version bump or new final delivery claim. No API activation, UI numbering, financial core change, source data edits or existing snapshot mutation. Downgrade empty sidecar works; populated sidecar downgrade refuses destruction, while failed transaction/retry/reconstruction preserve identities/history.

T1 must verify actual schema upgrade/down/up on SQLite and real PostgreSQL, data-bearing backfill/retry/late rollback, exact original legacy-table/source digest preservation, stable-ID/unknown-config/history reconstruction and actual evaluator parity; diagnostics at exact locations, duplicate legacy revisions not merged, wrong-year/parent/row binding refusal, raw SQL UPDATE/DELETE immutability. Fresh exact-head full suites, Codex review and actual-head CI before integration. Phase2–5 remain active queue: real editor/numbering/preview, ALL writer shared lock/epoch or explicit cutover refusal + actual races, versioned unified workbook/UI journey, then recognizable versioned Setup and upgrades from188 AND192 if installed package uncertain. Existing192 artifact16210558423/hashba116cd0... is an available candidate, not known customer-installed; test both paths at final delivery. No request-complete claim until final downloadable EXE verified and installed journeys PASS.

## Implementation checkpoint — NOT acceptance

Uncommitted experimental schema17/service/codec exist. PostgreSQL16.14 runs locally
from npm embedded-postgres outside repository. Two synthetic tests on BOTH SQLite
and real PostgreSQL passed (4 cases): idempotent capture/history reconstruction,
raw UPDATE/DELETE refusal, mapping retention and exact unresolved-row diagnostic.
Existing schema/probe/binding subset:46PASS. Domain mypy23PASS. Direct services
mypy invocation currently reports12 errors in imported models/workbook/ledger
modules; not a green gate and not yet compared independently against base.

The implementation is deliberately NOT complete03C: bindings still contain legacy
handles plus UUID lookup; no approved parent/position reconciliation; no actual
production-evaluator persisted parity, late rollback or race evidence; CI not
wired; independent exact-head T1 not run. Do NOT publish this as accepted migration.
Next: close these gaps, test tampered codec/ownership, migration data/down/up,
all-source digest preservation, then fresh T1+actual-head CI before PR merge.


## Superseding checkpoint — #193 runtime integration

Old implementation checkpoint above is historical. Bindings now persist UUID keys
and UUID note/row destinations, and the actual note engine accepts explicit frozen
workspace_revision context. Insert synthetic8 between7/8, old8→9: destination UUID
and9007199254740998 stay unchanged; editing +5→+6 changes only amount to9007199254740999.
Default financial evaluation intentionally remains legacy until stage2 fencing.
Reconstruct validates year/kind/row ownership; capture never rewrites legacy tables.

Mypy diagnosis commands: fresh venv + `pip install -e '<checkout>/backend[test]'`;
`python -c 'import aram_backend; print(aram_backend.__file__)'`; from backend run
`mypy src/aram_backend/domain` and `mypy src/aram_backend/services`.
Old venv imports `/tmp/aram-delivered-upgrade-t1/backend/src/aram_backend/__init__.py`
and reproduces12errors. Fresh base2aa8c50 imports
`/tmp/aram-03c-base/backend/src/aram_backend/__init__.py`:23domain/41services PASS.
Fresh candidate imports `/home/user/Aram/backend/src/aram_backend/__init__.py`:
23domain/42services PASS. No claimed baseline defect; prior report corrected.

Added real-dialect late rollback/retry, two capture overlap, legacy-writer overlap,
empty schema downgrade/up and populated-history downgrade refusal. Exact-head full
T1+CI still required; no merge or accepted completion claim yet. Allowed paths now
include note_engine.py (explicit persisted-revision evaluation only), status/log.

## Review corrections (supersedes9446cc7)

Findings4852340599/610/621 are valid; no acceptance of9446cc7. Keep last verified
`decisions` independently from current evaluable `bindings` so missing targets
remain unresolved across future title edits. Captured legacy PKs are reserved by
raw-SQL INSERT guards on notes/rows/mappings, including auto-reused SQLite IDs;
a legacy insert attempting reuse explicitly fails instead of inheriting a UUID.
Normal uncaptured-year inserts remain unaffected. This is a deliberate narrow
legacy-write refusal until stage2 UUID editor; no fabricated new identity lifetime.
Historical root preview accepts workspace_year_id+revision without a live note.
Tests cover all three findings on SQLite and real PG; first full T1 stopped after
review requested changes, never PASS. Rerun exact new SHA in a fresh clone.

Second review4852400690/697: protect immutable table duplicate INSERT keys before
SQLite REPLACE can delete conflicting rows; no reliance on recursive_triggers.
Wrap BindingError in contextual NoteEngineError, matching legacy evaluator.
Highest-row auto-ID reuse test explicitly asserts DB refusal on SQLite and PG
explicit-PK analogue. Second T1 stopped (not PASS); rerun final-head full gates.
