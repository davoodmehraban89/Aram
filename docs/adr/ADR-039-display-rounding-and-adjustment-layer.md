# ADR-039 — Display-line rounding + audited adjustment layer (B1-01/02/03)

- Status: accepted
- Date: 2026-12-05
- Scope: product engine (statement build) + measurement data. Implements booklet 3
  B1-01 (pack foundation), B1-02 (per-display-line rounding, K-2), B1-03 (adjustment
  layer, K-3) under ADR-038. Does not change ADR-033/034/035/037, protected data,
  or the ~1,500-line PR cap.

## Context

The 1404 baseline (PR #127) was 17/5357: BS 16/16 MATCH but IS 1/6 — note 6 combined
COGS+SG&A, note 7 absent, notes 8/9 off by a reclassification, tax 20-3 absent.
Forensics (PR #126, `docs/analysis/`) proved: K-2 the official rounds each display
line half-up to million rial then sums (COGS exact at row level; SG&A needs 11
nature lines); K-3 the official IS column 11 records a ±1,111,554 reclass between
notes 8/9; K-1/K-5 the tax charge is a derived roll-forward, not a raw-row round.

## Decision

1. **Pack foundation (B1-01).** `domain/pack.py` validates versioned pack JSON
   (`StatementTemplate`/`NoteSpec`, kinds K1–K9, sources L/D/M/B/X, internal→printed
   map). Company strings live only in `packs/` + DB; `test_pack_generality.py`
   forbids them in product source and proves a second company builds from a pack
   alone. Merged PR #128.

2. **Per-display-line rounding (B1-02).** `statement_build` gains a per-note
   `rounding_unit` (`row`|`total`, pack data, default `total`). `row` rounds each
   ledger row half-up to million rial **then sums** (K-2), stored as whole
   million-rial; `total` keeps the exact rial sum (rounded once at export). The
   company kol-split (ledger note 6 → printed 6/kol71 COGS, 7/kol81 SG&A) and the
   unit are data (`tools/golden_is_rules.json`), never source code. Merged PR #129.
   Result: IS 6 MATCH −245,897,444; BS 16/16 preserved.

3. **Audited adjustment layer (B1-03).** `domain/adjustment.py` defines a documented
   `Adjustment` (kinds `reclass`/`derived`/`rewrite`; signed million-rial; mandatory
   reason + evidence). `build_statements` applies adjustments to the target note's
   presentation total after rounding and records each in the hash-chained audit log
   (`services/audit.append_entry`). No new table/migration for P0 — the audit chain
   already provides who/when/why/evidence; a persistent adjustment table + the
   two-person manual-input approval workflow land with B1-09/F1-03 (P5).

4. **Company adjustments are documented data, not estimates.**
   - Notes 8/9: ±1,111,554 reclass, evidence = official IS column 11 (K-3).
   - Note 20-3 (tax): derived charge = closing provision 8,833,412 − opening
     4,285,509 + tax paid 149,426 = 4,697,329. Closing/opening are ledger-derived
     (note-21 provision, 1404/1403); **tax paid is a documented manual input** cited
     from the official tax note (sheet '28'). The amount is computed from documented
     components, never copied from the answer nor estimated (§8 rules 11/13).

5. **Note 7 residual is honest.** SG&A's best ledger-only grouping is sum-then-round
   = 62,814,142 (Δ1 vs official 62,814,143). Exact MATCH requires the owner
   account→nature allocation pack (the 11 official nature lines are not encoded in
   the ledger). It is classified **ROUND**, not passed; no allocation is invented.

## Consequences

- P0 gate met: IS **6/6** built — 5 MATCH (5,6,8,9,20-3) + 1 ROUND (7, documented).
  Headline 17→21/5357; statement 21/28; VALUE_DIFF 0; BS 16/16 preserved. Remaining
  MISSING_ENGINE = CF (P3) and note tables (P2+).
- The engine stays general; all company specifics (split, units, adjustments) are
  JSON data. The measurement-side rules file is superseded by the production pack
  loader (B1-05, P2).
- Formal two-person approval of manual inputs (the tax-paid figure) is deferred to
  P5; for P0 the adjustment is documented + audited, applied in the verification
  pipeline, not an approved production output.
