# ADR-013 — Sign convention and meaning of closing (OD-02, C-01)

- Status: Accepted (evidence-based, booklet section 17)
- Date: 2026-12-03

## Context

Booklet OD-02 defaults to debit-positive / credit-negative with
`closing = opening + debit − credit`, and requires choosing the convention that
satisfies C-01 on all rows and C-02/C-06 on the data — not guessing.

## Evidence (read-only probe of `data/source_ledgers/source_1404.xlsx`, 252,898 rows)

| Convention | C-01 rows satisfied |
|---|---|
| **debit-positive**: `opening + debit − credit − closing = 0` | **252,892 / 252,898 (99.998%)** |
| credit-positive: `opening − debit + credit − closing = 0` | 94,152 / 252,898 (37.2%) |

- C-02 under debit-positive: total debit == total credit ==
  10,823,163,409,740,108 rial; sum of closing == 0. **Holds.**
- The 6 residual C-01 rows are recorded as data quirks to be reconciled in the
  Phase-1 golden comparison (OD-08), not silently corrected (P-01).

## Decision

- **Debit-positive, credit-negative.** `closing = opening + debit − credit`.
- C-01 is evaluated per row as `opening + debit − credit − closing == 0`.
- Credit-nature accounts (liabilities, equity, revenue) carry negative closing
  balances under this convention; the display layer applies the statement sign
  policy separately (the pilot engine already does this for BS/IS).
- The 6 exceptional rows are surfaced, never auto-fixed; they belong in
  `docs/discrepancies.json` once the Phase-1 golden run characterizes them.

## Rejected options

- Credit-positive closing — fails C-01 on ~63% of canonical rows.
- Per-account nature flipping before C-01 — unnecessary; the raw ledger already
  satisfies debit-positive C-01 almost universally.

## Acceptance / proof

- Unit tests: C-01 passes for debit-positive rows, fails for a flipped row.
- Real-data evidence test (read-only, skipped if data absent) asserting the
  debit-positive pass rate dominates credit-positive.
