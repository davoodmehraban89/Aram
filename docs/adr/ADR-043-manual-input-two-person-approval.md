# ADR-043 — Manual-input persistence + two-person approval (B1-09/F1-03)

- Status: accepted
- Date: 2026-12-05
- Scope: product model + service + migration (documented manual inputs). Implements
  booklet 3 B1-09/F1-03 (P5 keystone, pulled forward — it unblocks every owner
  M-data path). Does not change ADR-033/034/035/037, protected data, or the
  ~1,500-line PR cap.

## Context

The adjustment (B1-03), restatement (B1-04), and note-table (B1-05) engines all
consume owner/analyst figures that are absent from every ledger (gas volumes,
category splits, cost-nature allocations, tax paid, restatement deltas,
narratives). Until now those were passed as in-memory arguments. The product needs
a persistent, audited, two-person-approved store so the owner can enter them with
evidence and separation of duties (§8 rules 11/13: documented manual input only,
no estimates; undetermined blocks approval).

## Decision

1. **`ManualInput` model + `manual_inputs` table** (migration `20261205_10`).
   Year-owned; `key`, exactly one of `value_mr` (signed million rial) /
   `value_text` (narrative) enforced by a DB XOR check, mandatory `reason` +
   `evidence`, `status` (pending/approved/rejected), `created_by` (maker),
   `approved_by` (checker), `version`. Unique (year, key, version); re-submission
   after rejection adds a version; approved inputs are immutable in place.

2. **Two-person approval (`services/manual_input.py`).** `create_manual_input`
   (maker) → pending; `approve_manual_input` (checker) requires
   `approved_by != created_by` — the maker can never approve their own input (the
   core of F1-03); `reject_manual_input` returns it for re-submission. Every step
   writes a hash-chained audit entry (`manual_input.create/approve/reject`).

3. **Engines consume only approved inputs.** `approved_inputs(session, year_id)`
   returns the latest approved value per key; pending/rejected/absent keys are
   omitted, so the caller treats them as undetermined (never zero). Wiring this
   reader into the adjustment/restatement/note-table build paths follows.

4. **Locked-year immutability.** `manual_inputs` joins `_YEAR_TABLES`, so the
   year-lock triggers guard it. `install_triggers` now guards only tables that
   exist, keeping it safe during downgrade-to-base after a year-owned table is
   dropped (fixed a latent round-trip fragility). Migration round-trip
   (upgrade→downgrade base→upgrade) verified on SQLite; PostgreSQL runs in CI.

## Consequences

- The owner M-data path is persistent, audited, and separation-of-duties enforced;
  no estimate can enter the product. The detailed note-table / restatement cells
  remain gated on the owner actually supplying approved inputs (data, not code).
- `test_schema_r4.HEAD` advances to `20261205_10`. No company constant in product
  source; values are data. Current-period statement behavior unchanged.
