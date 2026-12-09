# ADR-050 — Draft editor commands and retained graph overlay (PROPOSED)

Status: PROPOSED for bounded draft implementation; not financial activation.

Retain original source evidence and UUID formula decisions unchanged. Append an
`editor_graph` to each edited immutable revision for parent/position/display/type
and full config state; do not overwrite old graphs or fabricate legacy IDs for
new UUIDs. Explicit production-engine revision preview consumes this graph, while
default financial paths remain legacy. New insertion rows are not supported until
the versioned row editor is implemented. No client graph is an apply authority.

New commands own a fresh transaction and the same broad source/head locks as
capture. Check fiscal Draft, actual relevant DB source/provenance epoch, expected
head and digest, replan server-side and persist registry/revision/head/immutable
receipt atomically. Explicitly flush FK parent before receipt. Identical
actor/year/key+command retry returns its original immutable receipt even after
later edits; differing reuse refuses. Recapture after changed live source must
not silently discard editor history. Empty downgrade works; populated receipts
refuse destructive downgrade and require a verified-backup recovery plan.

This only serializes the draft transaction. Legacy writers still operate after
commit, so new commands reject subsequent source drift. It is NOT all-writer
cutover fencing, external SourceStore/pack-files attestation, authenticated UI or
complete stage2. Activation stays disabled pending those separate executable gates.
