# WIN2-04E — authenticated shared workbook HTTP workflow (next)

M0 base: accepted205 squash8e43eb0c0f36a4e9be89f6d547dc41bd6a98d45e,
verdict7585707104; fixed branch reconciled0f7c7b2 exacttree/pushed.
Architecture/role prompts unchanged. Sole-agent roles
run sequentially with shared-file writers serialized after205 acceptance.

Goal: normal authenticated web/desktop client can download a versioned workbook,
upload for read-only semantic preview, then confirm EXACT selected bytes/hash
with request key using accepted locked service. No client graph/actor/bindings
are trusted. Existing draft capture is explicit, not a hidden GET-side write.

A1 contract decisions to implement/test:
- Current v1 codec intentionally rejects Ledger rows with ledger_mode=keep.
  Do NOT export an invalid keep+Ledger file or silently discard edited rows.
  Default current-structure export uses keep and empty Ledger, clearly labeled.
  A separate explicit include-ledger/replace choice exports full raw current
  Ledger and sets replace; preserve general/subsidiary/full identity separately.
  User must deliberately choose this option, never default replacement.
- Export original retained notes/row sorting/bindings/config as IDs+versions;
  exclude typed statement/section from configuration_patch_json (separate fields).
  Current records op=keep until explicit operation chosen, no omission deletion.
- Blank/sample/current share selected company/year/current revision/fingerprint.
  Sample is clearly SYNTHETIC, for isolated empty periods; never mix copied real
  figures into a sample or claim a wire-valid sample is applicable to populated
  periods. Reject unsafe sample scope or explain before any confirmation.
- Preserve parser limits: no truncating real ledger beyond protocol row/byte
  bounds. Report a bounded error and keep large-ledger performance gate OPEN.

B1 allowed prospective: new workspace_workbook_api.py and services/workspace_io.py;
main.py router registration; tests/test_workspace_workbook_api.py and
 tests/test_workspace_io.py; this order; status/log. No205 service changes unless
new exact-base order explicitly identifies an integration defect with regression.
Auth launch/current_user same core; _writer roles ADMIN/PREPARER for preview/confirm.
Limit uploaded bytes BEFORE parsing; selected year/company derived from DB, actor
from authenticated user. Preview produces structured Persian sheet/row/column
errors plus content hash/current scope/dependency summary, no writes/source receipts.
Confirm reuploads exact bytes plus expected SHA256/requestkey; replan/freshness under
lock in service, never trust preview proposal. Distinguish413/422/409/403/404.
No source path/internal file-store root exposed in HTTP errors or JSON.

F1 next disjoint UI contract (read-only now): after API ready, normal Persian/RTL
panel captures draft explicitly then exposes clearly labeled blank/synthetic/
current-structure and explicit ledger-replacement downloads; keep selected file
and preview hash together, discard preview on file/period change, refresh saved
revision after commit, stable request key across lost-response retry. New focused
UI order/allowed paths required; no financial default build cutover implied.
D1: no new runtime dependency, same desktop/web core, existing source store and
unsigned CI packaging; no new infrastructure/tag/release. Source-byte restore
and final delivered188AND192/all later exact EXE upgrades remain separate gates.
T1 independent exacthead ownclone/venv: actual HTTP auth/nonwriter/expired/wrong
scope/stale/hash/filechange/oversize/latefailure/retry, download bytes reopen,
full current ledger roundtrip where protocol permits, preview leaves all tables
unchanged, confirm durable fresh read. No route mocks for final browser workflow.
Expected output focused PR with exactSHA/diff/CI/review/T1 evidence before merge.

Continuation checkpoint: services/workspace_io.py now prepares locked read-only
preview with structured Persian errors/hash/dependencies and hash-bound selected
file confirmation delegating to205 replan.4actualSQLitePG tests PASS5.34s/module
mypyPASS; preview leaves every DB table unchanged, wrong hash rejects before any
write, matching hash yields retained revision. No HTTP router/auth endpoint,
download exporter or frontend is implemented yet; NOT an accepted04E candidate.
Uncommitted service/test/order are outside205. Next implement workspace_io exports
and authenticated workspace_workbook_api routes + actual HTTP regression tests,
then full exactheadT1/CI/review. First command git fetch origin source-data-cleanup;
verify base8e43eb0c0f36a4e9be89f6d547dc41bd6a98d45e and this order. Keep hashes
with selected file, never client proposal/actor authority. Shared writer serialized.

Integration defect/allowed-path extension: actual HTTP basename lineage regression
on base205 service defaults proved1SQLiteFAIL1PGskip before fix (/tmp/aram-206-
lineage-baseline.log): uploaded downloaded-current.xlsx saved only hash filename.
Allow workspace_import.py OPTIONAL basename parameter, default unchanged for205
internal callers; API passes validated basename, identical byte/key replay keeps
FIRST stored name. Never change blob path or overwrite old SourceDocument names.
No prompt/architecture change; this is required uploaded/downloaded lineage.

Implemented candidate: authenticated GET workbook + POST preview/confirm router,
registered in common main.py; server-derived company and actor, bounded read,
MIME/.xlsx attachment/no-store, explicit draft capture, byte/hash-bound confirm
using205. Blank/current-structure keep and explicit raw-ledger replace exports;
synthetic sample only in empty captured period. Retained child/root/bindings/
configuration/unknown exact fields survive current export/reimport. Oversize
export is413; invalid uploads422, stale/hash409, nonwriter403, absent year404,
byte-store failure503, unexpected late DB failure generic500 with no path leak.
74localactualSQLitePG cases PASS96.31s (IO+HTTP+atomic regression); services50
mypyPASS. Includes empty-period capture/sample/download/upload/retained evaluate,
reopen/retry/server actor ignoring forged input, reviewer/expired auth, preview
all-table no writes, late HTTP receipt failure all-table rollback+retry, raw
>2^53 ledger/child stable binding roundtrip, uploaded basename preservation.
No frontend panel/browser flow for this new API implemented yet; old app browser
regressions are not new workbook UI acceptance. Full exactheadT1/CI/review pending.

Owner review correction (same206, before UI acceptance): baseline df6d67a
2SQLiteFAIL2PGskip (/tmp/aram-206-review-baseline.log) proved direct confirm
accepted client hash without server preview, and missing before/after changes.
Old independent run stopped WITHOUT verdict after403focusedPASS5skip; old green
CI/review and owner's13SQLitePASS are not corrected-contract acceptance.

Revised API: successful preview returns server-only HMAC preview_id bound to
purpose/userID/company/year/exact content SHA. File bytes include base revision,
digest and source fingerprint. Confirm requires preview_id in multipart; missing
422, forged/another actor/scope/content409. Persistent random256bit signing key
in source-store root .workbook-preview.key (NOT source bytes), atomic hardlink of
complete0600 tempfile; parallel issuance never reads partial key. DB remains
read-only during preview; no source registration. Keep key private with backend
storage; no per-process key, regeneration, client-derived signing secret, expiry
that would break receipt recovery, or raw-source storage in browser. Missing key
creates new secret: previous previews fail closed, never bypass authorization;
corrupt/unreadable key503. Exact205 locked replan still required for first import;
old authorized file/key returns original immutable receipt after later head or
new client/process, never fresh import on stale authorized preview.

Preview changes.notes/formula_rows/mappings lists stable identity, operation,
complete before/after (null for insertion/deletion). Note parent+position address
moves, mapping account/kind/note retargeting, bound formula calls+expression+
source row carry identity-level effects; exact Decimal fields stringified, no
float conversion. ActualDBHTTP regression deletes note1, moves note2, changes
row10 bound target8→new11, reports new mapping; purediff additional coverage.
84SQLitePG IO+HTTP+atomicPASS107.37s/services50mypy/ruffPASS. Test harness missing
sha256 import caused1FAIL83PASS before correction; not production acceptance.
Restart exacthead independent ownclone/venv+allCI/review after push; no merge yet.
04F remains separate/uncommitted; update client to send preview_id, render effects,
and cover response lost AFTER commit then page reopen/reselect EXACT same bytes/
metadata key before enabling normal confirmation acceptance. No prompt/role edits.
