# ADR-052: Explicit authenticated draft editor, separate from financial activation

Status: PROPOSED — exact-head independent acceptance pending.

## Decision

Expose merged capture/preview/apply and production-engine retained evaluation via
an authenticated dedicated draft API. NotesManager opens a clearly labeled draft
panel. Browsing never captures; user explicitly requests sidecar creation.
Admin/preparer can capture/apply; authenticated reviewer can read/preview/evaluate.
Authenticated server username is the actor; body actor/graph/bindings/config/row
IDs are forbidden. Typed metadata patches preserve unknown source configuration.

Extract retained_graph for read-only historical reconstruction; current-head
validation remains required for planning. Apply always delegates to merged fresh
transaction source/head CAS and immutable actor/year/request-key receipts.
No client preview graph or ephemeral insertion UUID authorizes a write.

Client persists exact pending command/key before apply in per-user/year tab
sessionStorage. Network uncertainty cannot mint a new command key accidentally;
remount retries the same receipt. Draft component is keyed by year; obsolete
async load completion cannot replace another period's graph. Historic revisions
are read-only in UI and stale attempts still fail at service apply.

## Boundaries

No financial-default activation, irreversible source-seal route, legacy build/
status replacement or external byte/restore attestation. Explicit draft engine
results are NOT approved financial statements. Rows/formulas remain immutable
through this editor; full versioned row editing and unified Excel follow.
Read documents bounded5Mcharacters, history latest200 revisions; request fields
strictly bounded. Earlier history can be requested by explicit revision URL.
No amount becomes a JS Number: evaluation values remain string rial.

## Verification / recovery

Real auth/role/unknown body fields, SQLite/PostgreSQL API/history/replay/source
isolation tests plus real normal-app browser sequence are required. Fresh exact
head full T1 + actual-head CI/external review before squash. Revert routes/UI to
roll back exposure; sidecar records/receipts remain immutable. Do not downgrade
populated history or overwrite sources. No installer/release claim from merge.
