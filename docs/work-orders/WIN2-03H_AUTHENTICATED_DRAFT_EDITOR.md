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
