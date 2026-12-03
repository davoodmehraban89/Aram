# ADR-012 — Money scale, storage, and rounding (OD-03, P-02, D-03)

- Status: Accepted (evidence-based, booklet section 17)
- Date: 2026-12-03
- Supersedes: the implicit `Numeric(24, 4)` money storage in `models.py`.

## Context

`StatementLine.mapped_total` used `Numeric(24, 4)`. On SQLite (the default
`sqlite:///` install) SQLAlchemy stores `Numeric` as **float**, silently rounding
large rial amounts (debt D-03). Booklet P-02 forbids float anywhere and requires
scaled-integer storage with `Decimal` in Python.

## Evidence (read-only probe of `data/source_ledgers/source_1404.xlsx`)

- 252,898 data rows streamed; **zero fractional-rial cells** across
  `OPENING / Debit / Credit / CLOSING`.
- Magnitudes reach ~1.08e16 rial (total debit == total credit ==
  10,823,163,409,740,108), well within signed 64-bit (`BIGINT` ≈ 9.22e18).
- Official statements (`data/official_statements/financial_1404.xlsx`) state
  **"(مبالغ به میلیون ریال)"** — amounts presented in **million rial**.

## Decision

1. **Storage scale = 0 (full integer rial).** Amounts persist as exact scaled
   integers in a `BIGINT` column via the `Rial` `TypeDecorator`
   (`backend/src/aram_backend/domain/money.py`); Python side is `Decimal`.
   `float` is rejected at bind time; fractional rial raises loudly (P-09).
   Works identically on SQLite and PostgreSQL.
2. **No rounding in storage or calculation** (OD-03). Compute in full rial.
3. **Display scale = million rial**, detected from the official statements.
   Rounding is **half-up**, only in the output layer, through the single central
   `round_half_up` function.
4. **Rounding-difference allocation** uses the largest-remainder method
   (`allocate_remainder`) so displayed rows sum exactly to the displayed total;
   the allocation is deterministic and recorded.

## Rejected options

- `Numeric(24,4)` (float on SQLite) — silent rounding, violates P-02.
- Storing million-rial directly — loses rial precision and contradicts OD-03
  ("store and calculate in full rial without rounding").
- A non-zero scale — unnecessary; the canonical data has no fractional rial.

## Acceptance / proof

- Hypothesis property test: exact `Decimal -> BIGINT -> Decimal` round-trip for
  integers up to 18 digits (D-03).
- `float` and fractional rial rejected.
- `allocate_remainder` rows sum to `round_half_up(total)` for random inputs.

## Dependency note (booklet section 19 requires an ADR for new dependencies)

`hypothesis` is added to the `test` extra solely for the property-based tests
mandated by booklet section 14. It is a test-only dependency, pinned.
