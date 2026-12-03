# ADR-016 — Reopen model and locked-year immutability

- Status: Accepted (Phase 0, D-07)
- Date: 2026-12-03
- Booklet: §7 (Reopen), §12 (D-07), P-07/P-08; §5

## Context

A LOCKED fiscal year must be immutable even against raw SQL. Reopening must be a
controlled, audited act that never silently rewrites locked data. The database
already enforces the DRAFT→APPROVED→LOCKED lifecycle via triggers
(`protect_fiscal_year_transition`); D-07 adds the row-level guards.

## Decision

### Locked-year immutability (D-07)

Database triggers block INSERT/UPDATE/DELETE on every year-owned financial table
when the owning fiscal year is LOCKED: `ledger_balances`, `account_versions`,
`note_definitions`, `note_rows`, `mapping_rules`, `financial_statements`,
`statement_lines`, `source_documents`. The owning year is resolved directly
(`year_id`) or through the parent (note→definition, line→statement), matching the
application-level `_year_id_for` guard. Triggers run for SQLite and PostgreSQL via
dialect-specific generation, so raw SQL cannot bypass them (P-08).

### Reopen

- LOCKED → APPROVED is allowed **only** when a `ReopenRequest` with status
  `approved` exists for the year. Without it, the transition trigger blocks the
  change. The existing transition trigger is extended to permit this path.
- Reopening never edits locked rows: it produces a **new statement version**
  (`FinancialStatement.version + 1`) and the changes are recorded as adjustments
  with a reason. The original locked snapshot remains queryable.
- Every reopen and every adjustment is written to the hash-chained audit log
  (D-07): `AuditEntry(previous_hash, payload_hash, chain_hash)` where
  `chain_hash = SHA256(previous_hash || payload_hash)`. Any edit to a past entry
  breaks the chain and is detected by `verify_chain`.

### Audit log

`AuditEntry` is append-only: triggers block UPDATE and DELETE. The chain is
verified on demand and before final approval. Actor and timestamp are recorded.

## Consequences

- Raw SQL cannot mutate a locked year; the only path is an approved reopen that
  versions the output and leaves an audited adjustment trail.
- The audit chain gives tamper evidence independent of the database's own
  integrity.
- Phase 7 builds the full ReopenRequest workflow and adjustment layer on this
  foundation; Phase 0 establishes the model, triggers, and chain.

## Rejected alternatives

- Application-only immutability: bypassable by raw SQL (violates P-08).
- Mutable audit rows with a "deleted" flag: breaks tamper evidence.
