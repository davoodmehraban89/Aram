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

## PR204 correction gate (owner independent review)
Baseline9bb3f71693d0705a9206bcaf7978ee2316927ed4 new regressions19FAIL17PASS
53deselected; PR evidence7583738310. Correct only existing allowed files:
1. acct uses actual note_engine._FIELDS; statement_balance rejected until engine
   supports it (it remains a valid optional stored ledger amount, NOT acct field).
2. Validate both row dependency DAG and whole-note call graph, matching evaluator
   stack. A0->B0 and B1->A1 has no row cycle but fails whole-note evaluation;
   reproduced in actual SQLAlchemy-backed evaluator, not just a synthetic graph.
3. Delete/keep subnote parent matches immutable base before deleting; row/mapping
   final root must be root and explicit child belongs to it. Subnote root number,
   title, statement, section conflict produces Persian root_context diagnostics.
4. All five imported money fields must fit signed BIGINT before proposal exists;
   inclusive -9223372036854775808/+9223372036854775807 allowed, outside rejected
   with exact physical sheet/row/column. This is storage safety, no new rounding.
92development semantic tests PASS/97%modulecoverage; previous T1 stopped and
not accepted. Fresh revised-head ownclone/venv/fullbackend/CI/review mandatory.
No changes to architecture/role prompts. Atomic persistence still next slice.
