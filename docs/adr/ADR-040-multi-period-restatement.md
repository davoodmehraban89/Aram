# ADR-040 — Multi-period columns + RestatementSet (B1-04)

- Status: accepted
- Date: 2026-12-05
- Scope: product domain (multi-period presentation). Implements booklet 3 B1-04
  under ADR-038/039. Does not change ADR-033/034/035/037, protected data, or the
  ~1,500-line PR cap.

## Context

The official statements present three amount columns per note: the reporting
period (1404), the prior period **restated** (1403 restated), and the prior period
**as reported** (the opening basis). Forensics (`docs/analysis/`) measured that the
restatement is absent from every ledger (e.g. 1403 assets as-reported 369,190,079
vs restated 543,973,917; total assets restatement +174,783,840 million rial). The
restatement is therefore owner/analyst input, not a ledger derivation.

## Decision

1. **Three columns are the presentation contract.** `domain/restatement.COLUMNS =
   (current, prior_restatement, prior_opening)`. `three_column(current, prior,
   restatement, statement)` combines the reporting-period totals, the prior
   as-reported totals, and the documented restatement deltas into the three
   columns; `prior_restatement = prior_opening + delta`. A note absent in a period
   yields `None` for that column (never zero — §8 rule 13).

2. **RestatementSet is documented manual input.** `RestatementSet(year, entries)`
   holds per-note signed million-rial deltas (`prior_restatement − prior_opening`),
   each with a mandatory reason + evidence citation. `RestatementError` on any
   structural defect; bool/non-int amounts rejected. The engine applies deltas
   arithmetically and never guesses a restatement (§8 rules 11/13). Amounts live in
   packs/DB data, not source code.

3. **Phasing.** This PR delivers the domain contract + column arithmetic (the P1
   foundation, analogous to B1-01). Wiring the multi-period build (prior-period
   statements from the ledger) + the documented restatement data + the three-column
   golden measurement and the F1-01 frontend presentation follow in subsequent P1
   PRs. The formal two-person approval of restatement inputs lands with B1-09/F1-03
   (P5), consistent with ADR-039's adjustment treatment.

## Consequences

- The product gains a general, data-driven multi-period contract; company-specific
  restatement amounts remain data. No engine behavior change yet (pure domain).
- Restatement is honestly treated as owner-documented input, not estimated; the
  prior-restated column is reproducible only once the documented deltas are supplied.
