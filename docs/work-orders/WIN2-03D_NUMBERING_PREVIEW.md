# WIN2-03D — Stage2 numbering/edit preview, no unsafe activation

A1 verified accepted base193 `1adc4f4bf4239fd5a09c5edc5da224a916ac1059`, tested source `9e94693a0cd97461b6005dd39663b06057d9a3de`; fixed branch history-only reconciliation `d5e6a4df3fdbd8ecad6234f02c0d800bc6fd043f` has identical tested tree. No open PR at start. User directs immediate stage2, no executive confirmation. Roles: A1 architecture/integration, B1 DB/API, F1 financial/note/Excel, D1 UI/packaging, T1 independent acceptance.

First bounded stage2 slice: immutable pure editor/numbering preview contract. Stable UUIDs, explicit parent/position, separate root/child numbers, same-year graph, preserve numbers by default; renumber only an explicit proposal. Insert/move/delete previews name old/new qualified addresses, formula and mapping destinations and dependency blockers. Preserve all unknown configuration. No automatic account classification; axes never become additive notes. No DB writes, activation, runtime API or UI mutation in this slice. Production apply must later replan under shared lock using exact revision/digest and server-issued IDs; preview is not authorization.

Allowed: new domain/workspace_plan.py, new focused tests; status/log/this order. Existing accepted193 source remains unchanged. Next B1 must design retained graph edits plus expected-revision apply and ALL-writer DB-level refuse-or-participate guards, real SQLite/PG operation pairs from WORKSPACE_WRITER_INVENTORY, source-store rollback policy; then D1 normal NotesManager UI, parent/type/section/position editing and Persian preview. Never activate merely because pure planning tests pass. Existing historical statement snapshots remain immutable.

Before any next merge: fresh exact-head T1, actual-head CI, architecture review, full diff/protected data verification. This is stage2 START, not complete normal-app editing or all-writer acceptance. Final versioned unified Excel and fresh/install188+192upgrade/Setup remain queued.

Review4852590429/438 valid: compact source sibling positions after delete/departure,
not only destination; configuration patches parse JSON numbers with Decimal and
encode numeric tokens without float conversion. Empty patch preserves original
configuration text.14focused regressions PASS; full independent exact-head gates
pending. This corrects only preview, not missing DB adapter/UI/apply/fencing.
Second review4852675388: explicit renumber affects selected sibling group only
(destination for insert/move, current for update/delete); no unrelated-root or
other-parent renumber. Root renumber may change qualified child addresses but not
child local numbers. First full T1 stopped for changes, not PASS.
