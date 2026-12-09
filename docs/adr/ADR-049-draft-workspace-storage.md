# ADR-049 — Additive draft identity storage (PROPOSED)

Status: PROPOSED; implementation experiment, not an activation decision.

Use opaque per-year UUID registry entries, append-only canonical revision documents,
and a draft-only head. Preserve each legacy ID/version independently. PostgreSQL
source-table locks and SQLite BEGIN IMMEDIATE protect capture only; they do not
solve all-writer fencing after activation. Legacy financial runtime is unchanged.

Current experiment retains legacy handles inside serialized bindings, associated
with UUIDs by the document registry. This does NOT yet satisfy the final UUID-only
runtime binding contract. Parent/type/position reconciliation, cross-year DB
constraints on graph edges, authoritative migration diagnostics, source/history
parity and real races remain acceptance gates. No hierarchy is inferred from
printable numbers. Existing configuration JSON is retained verbatim semantically.

Populated sidecar downgrade refuses destructive history loss; transaction rollback
and empty-schema downgrade require separate real-dialect acceptance tests.
