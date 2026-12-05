# ADR-042 — Multi-period build wiring + three-column measurement (B1-04)

- Status: accepted
- Date: 2026-12-05
- Scope: product service (multi-period build wiring) + measurement tooling.
  Implements the build-side of booklet 3 B1-04 under ADR-040/041. Does not change
  ADR-033/034/035/037, protected data, or the ~1,500-line PR cap.

## Context

ADR-040 delivered the pure-domain three-column contract (`current`,
`prior_restatement`, `prior_opening`) and `RestatementSet`. The build-side wiring
was deferred: assembling the columns from two built periods and measuring them
against the official workbook.

Forensic measurement on the real data (read-only) established the completion
boundary:

- Each year's ledger reproduces **its own** workbook's current column: 1404 BS
  16/16; 1403 as-reported BS 12/15 vs `financial_1403.xlsx` (the 3 gaps are
  ROUND ±1 on two recomputed totals and one zero-value row).
- The 1404 workbook's **comparative** columns are a *re-presentation* of 1403, not
  its raw ledger build. Note 10 (total assets): official opening col 10 =
  429,540,560 vs the raw 1403 ledger build 328,178,322; official restated col 8 =
  502,938,206. Neither comparative column equals the raw prior ledger, and the
  per-note relationship is non-uniform (recomputed totals vs reclassified
  components). Reproducing them requires the owner's documented re-presentation +
  restatement deltas, which are absent from every ledger.

## Decision

1. **`services/multi_period.py` wires the build.** `build_multi_period(session,
   current_year_id, prior_year_id, restatement=..., statement_types=...,
   current_adjustments=..., prior_adjustments=..., actor=...)` builds each period
   from its own ledger via `build_statements`, extracts per-note million-rial
   totals (`note_totals_mr`, half-up), and assembles the columns with
   `domain/restatement.three_column`. `restatement.year` must equal the prior
   fiscal year (`MultiPeriodError` otherwise). Every applied restatement entry is
   recorded in the hash-chained audit log (`restatement_applied`).

2. **No fabricated restatement.** An empty `RestatementSet` leaves
   `prior_restatement == prior_opening` (the raw prior build). A note absent in a
   period yields `None` for that column, never zero (§8 rule 13). The engine
   applies documented deltas arithmetically and never guesses them (§8 rules
   11/13). Company-specific deltas remain packs/DB data, not source code.

3. **Honest three-column measurement.** `tools/golden_multi_period.py` builds
   current + prior, assembles the columns, and compares to official cols 6/8/10,
   writing `docs/golden/MULTIPERIOD_<year>.md`. The current column reproduces; the
   comparative columns are classified VALUE_DIFF with the proven re-presentation
   cause (owner data), not engine bugs. This is a separate report; the headline
   golden metric (`MATRIX_<year>.md`) is unchanged.

4. **Phasing.** The documented re-presentation/restatement DATA and the F1-01
   frontend three-column presentation follow. Formal two-person approval of
   restatement inputs lands with B1-09/F1-03 (P5), consistent with ADR-039/040.

## Consequences

- The product gains general multi-period build wiring; the comparative-column
  reproduction is honestly gated on owner-documented re-presentation data.
- No statement behavior change for the current period; the mechanism is additive.
- The measurement records the data boundary reproducibly rather than fabricating
  comparative figures.
