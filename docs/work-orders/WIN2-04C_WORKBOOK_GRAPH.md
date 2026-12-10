# WIN2-04C — workbook semantic graph proposal

M0 base: accepted203 squash383fdc4c13360fc17fc5c6128ee7b697b1fda348.
Independent T1 PASS/verdict7582488603; fixed branch reconciled33c4ecb.
Disjoint development began while203 T1 ran; publication follows acceptance.
One sole agent executes roles sequentially; no subagent availability is assumed.

A1 handoff: complete immutable proposal from trusted scoped snapshot, not a loop
of apply_change (that function owns/commits its transaction). Graph alone loses
mapping account/type and formula row metadata. Preserve richer row/mapping data.
Default omission retains data; explicit delete must leave final graph valid.
B1 allowed: backend/src/aram_backend/services/workspace_batch.py and
backend/tests/test_workspace_batch.py; this order; status/log. No overlapping203
paths, no DB writes/routes/migration/source file changes. Build typed immutable
proposal; exact scope/revision/digest/source checks; retained kind/version and
file-local temp IDs; root/subnote metadata; configuration patch; mapping targets;
safe formula parsing/server binding preservation, final dependency/cycle checks.
Exported binding JSON NEVER grants authority. Reject unsupported renumber policy
rather than silently ignore it. Trusted source/account membership checked.
F1 read-only handoff: reuse Persian CellError sheet/physical row/column diagnostics;
UI implementation deferred until authoritative transaction endpoint exists.
D1 review: no execution of workbook expressions/JSON; bounded existing codec,
no new dependency/network or changes to data/packs/samples. No installer changes.
T1: own fresh exacthead clone+venv; focused adversarial snapshot/file tests,
regressions and actualSHA CI/review. Late invalid operation returns NO proposal;
wrong company/year/stale/source, omission-vs-delete, retained bindings on renumber,
malicious bindings, removed/foreign/wrong-kind targets, safe grammar and cycles.
Expected output: focused PR+exact diff+T1 verdict in PR, not financial activation.

Atomic persistence is the immediate following slice: fresh locked revalidation,
one connection transaction for all operations/head/receipt, source-store recovery,
actualSQLite/PG stale/race/retry/latefail. This pure proposal does not satisfy it.

Execution observations (not performance claims):203 bootstrap reread AGENTS and
status/log in full although only current tail was relevant; governing sections
were needed, but repeated historical log output did not change the next action.
One observation is insufficient for an instruction optimization or speed/cost
claim. CI wait and local T1 execution are separate; no overall deadline imposed.

Current development:56semantic tests PASS/96%modulecoverage;122combined
codec+ledger+graph PASS/services48mypyPASS. Keep explicitly preserves retained
objects; update/move use nonblank note metadata as patch, config object merges
without losing unknown exact numbers. Row updates carry full row fields and
retain server sorting metadata; blank formula is structural, not zero.
Positions describe final sibling/row slots; conflicts fail, never auto-renumber.
Unsupported renumber policy fails closed. Binding JSON is ignored as authority.
The current richer Snapshot must be constructed from authoritative retained
metadata; it is not accepted from client JSON. Formula rows/mappings remain
proposal-local; persistence/normal-app use is NOT accepted by this slice.
