# ADR-049 — Additive draft identity storage (PROPOSED)

Status: PROPOSED; implementation experiment, not an activation decision.

Use opaque per-year UUID registry entries, append-only canonical revision documents,
and a draft-only head. Preserve each legacy ID/version independently. PostgreSQL
source-table locks and SQLite BEGIN IMMEDIATE protect capture only; they do not
solve all-writer fencing after activation. Legacy financial runtime is unchanged.

Persisted binding keys and destinations are UUID-only; legacy handles remain solely
in the source/registry bridge. Production `evaluate_note(workspace_revision=...)`
uses frozen revision inputs and UUID destinations, with the same ordinary formula
resolver/output logic; default runtime remains legacy until stage2 all-writer
fencing/activation is implemented. Reconstruction validates registry year/kind and
row-to-note target ownership. Unknown configuration survives semantically.
No hierarchy is inferred from printable numbers. Parent/type/position reconciliation
and the stage2 editor are not silently activated by this storage decision.

Populated sidecar downgrade refuses destructive history loss; transaction rollback
and empty-schema downgrade require separate real-dialect acceptance tests.
