# WIN2-03H — authenticated draft editor (starting checkpoint)

## Accepted base / recovery

PR197 c4f37e8d3b5bfa14fc436910b2dba1a308ef955d, tested91ddfa3. Full
fresh independent1051PASS42skip627.40s91.69%overall/domain97/frontend162PASS;
realSQLite/PG124PASS4dialect-specificskips82.71s, all7CI and current external
review7548098598 clean. Final verdict7548381243. Fixed branch reconciled385451b
with identical tree. No protected source/data/packs/samples/binary changed.

## F1 first retained experiment

`test_workspace_parent_history.py`: actual persisted root8→child7→child9→root,
same UUID and formula row identities, reconstruct earlier parent graphs after
later moves; actual engine derived value9007199254740998 in every revision.
Local2PASS SQLite/PostgreSQL, not a normal-app/Excel or new full T1 verdict.
This addresses the missing persisted move/conversion experiment in original187
finding4844076269; UI/full output lineage journey remains mandatory.

## A1/B1 next implementation contract (NOT IMPLEMENTED yet)

- Dedicated authenticated draft API, not implicit default runtime activation.
  Actor always from server-authenticated user, never request body. Bound year
  and requested retained revision; unauthorized/read-only roles refuse before
  commands. Shared desktop/web core, no parallel financial calculation engine.
- Explicit capture action explains draft sidecar creation; simple browsing must
  not recapture changing sources or discard retained editor history. Diagnostics
  name legacy IDs/versions/config locations, no automatic number-group merging.
- Read retained graph/history and explicit actual-engine draft evaluation. Preview
  is not authority: apply re-plans under fresh transaction, verifies head/digest/
  source, then stores immutable actor/year/key receipt. Identical lost-response
  retry returns original revision even after later head changes.
- No client-supplied graph/UUID registration; insertion UUID server-owned. Rows
  remain immutable/reorder unavailable until versioned row editor implemented.
- Keep plain capture nonsealing. Do NOT expose irreversible source seal as a
  shortcut to unfinished build/status/byte-attestation/restore integration.
- Strict bounded request models; typed operation/parent/position/number/title/
  statement/section; preserve unknown config and exact JSON number tokens.
  Reject misuse of config patch for typed metadata. Request/graph size limits.

## D1 UI requirements (NOT IMPLEMENTED yet)

NotesManager clearly labels draft vs financial output, shows persisted revision,
qualified parent/child numbering, insert/move/delete/update/type/section fields,
preserve numbers default and explicit sibling-only renumber preview. Explain
formula/mapping/dependent-child blockers in Persian; no browser-only authority.
Use authenticated relative API calls. Clear edits/stale requests on year changes,
retain same request key for lost-response retry; no blind retry with new key.
Opt-in catalog only; no account auto-classification or invented allocations.

## T1 gates

Auth/role/year/source drift/unknown fields/dirty session/size validation, stale
preview/apply/replay race, inserted UUID integrity, actual editor operation and
reopen history/evaluation, explicit missing-versus-zero. Fresh exact-head own
checkout/venv/import path, full backend/frontend, actual SQLite/PostgreSQL,
external review/all actual-head CI before focused squash. No inherited197
acceptance. Existing final188AND192upgrade/full normal-user Excel/Setup gates
remain OPEN. No public financial activation until external byte attestation,
exclusive restore and versioned financial build/status adapters are proven.

## Implemented draft candidate (acceptance pending)

Authenticated `/years/{year}/draft` read/history, explicit POST capture, preview,
apply, and per-note actual retained-engine evaluation. Server actor only;
admin/preparer writes, reviewer read/preview. Strict extra-forbid typed commands;
no client graph, bindings, config JSON or row-ID insertion. Existing service
transaction/CAS/source/receipt logic reused unchanged. Historical read uses
extracted retained_graph with current-head validation mandatory for preview.
Read document limit5Mcharacters and history latest200. No runtime seal route.

Normal NotesManager button opens keyed DraftEditor. Parent/root/position/type/
section/number/title operations, explicit renumber and Persian blockers; graph
and source/target row UUIDs visible with exact string-rial evaluation. Pending
key+command stored before apply in per-user/year sessionStorage for identical
lost-response retry across remount/reload; no actor sent. Old async loads ignored
on unmount/year change. Legacy financial output remains separate and unchanged.

Local6API cases on realSQLite/PG PASS; frontend168unitPASS + added client/entry
coverage tests pending rerun. Real Chromium158 via temporary npm-installed
serverless binary (not shipped) + real migrated FastAPI backend UI journey PASS:
insert7/8, move old8 under7, dependency-blocked delete, safe inserted-note delete,
reload/reopen/history, retained formula target IDs/value9007199254740998. No
mock routes in that browser test. Missing Linux NSS libraries were supplied from
the same temporary browser package; initial launch failure was NOT app PASS.

Next command after checkpoint: `gh pr view 198 --json headRefOid`
then fresh own-checkout/own-venv T1 full backend/frontend+actualPG and real browser,
external exact-head review, all actual-head CI; squash only after all pass.
Following acceptance: unified Excel work order, full user journey, final Setup
with exact188AND192 upgrades. External source/pack byte attestation, exclusive
restore and versioned financial build/status gates remain OPEN. No public
financial/default cutover. This checkpoint is not acceptance or a final Setup.

### Review198 corrective pass

Valid4856295104/5122/5126 addressed: definitive apply rejection releases only its
matching pending command and reloads; uncertain network/5xx/auth outcomes keep
it. Unmounted late response compares exact stored command before cleanup, never
removes a newer pending receipt. Reviewers can prepare current-head previews but
cannot capture/apply. Approved-period can_write false even for admin, API apply
still rejects. Three dedicated UI regression tests and dualDB approved-period
API case added. Firstcef6826 full T1 stopped, NOT PASS; secret-gate synthetic
fixture individually allowlisted on exact password line, baseline unchanged.
All corrected-head full T1/CI/external review must restart. PR198 is DRAFT.

Second valid review4856393173: capture must guard Draft status inside its own
transaction, not only API role checks. Guard added after source locks before
any sidecar write. API can_capture false and disabled UI for protected empty
period. Direct service+HTTP approved/locked refusal/zero sidecar rows on actual
SQLite/PostgreSQL10APIcasesPASS11.82s; UI10focusedPASS.6ca9882fullT1 stopped for
fix, NOT PASS; repeat all current-head gates. This hardens the newly exposed
capture boundary rather than reimplementing accepted identity migration.
