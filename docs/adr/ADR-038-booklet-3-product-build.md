# ADR-038 — Booklet 3 adoption: statements & notes as data; P0 decision rules

- Status: accepted
- Date: 2026-12-03
- Scope: governance + product architecture. Adopts **Booklet 3 v1.0** (owner
  message, 13 آذر 1405) as the governing work order. Supersedes conflicting parts
  of booklets 2 / 2.1; their non-conflicting sections remain valid. Does not change
  ADR-033 (five roles), ADR-034 (delegated integration), ADR-035 (Alembic-only),
  ADR-037 (owner-only publication), protected data, or the ~1,500-line PR cap.

## Context

Booklet 2.1 (R1–R6) and the post-R6 program (PR #97–#125) delivered the ledger
pipeline, controls, BS/IS note-total mapping, outputs, and tooling. A full
reproduction (see `docs/verification/FULL_STATEMENT_VERIFICATION_FA.md`) confirmed
the engine is a **note-total mapper**, not a full statement generator: CF/EQ render
0 lines, the BS does not balance (no retained-earnings roll-forward), no note
tables are produced, and there is no restatement/comparative layer. Booklet 3
defines the product end-state (4 statements + notes 1–29 + optional budget) built
from versioned **packs**, with a cell-by-cell **golden matrix** as the only
progress metric, and phases P0–P9.

## Decision

1. **Booklet 3 is governing.** Work proceeds through phases P0–P9 (§7), one focused
   PR per work order, T1 gate in a separate phase, self-merge after PASS + green CI
   (ADR-034). The golden matrix (§6) replaces the "28 comparisons" metric.
2. **Statements and notes are data.** `StatementTemplate` and `NoteSpec` (table
   kinds K1–K9; sources L/D/M/B/X) live in `packs/` + database, never in source
   code. The internal→printed note map (K-4) is pack data.
3. **Accepted forensic corrections (Booklet 3 §2), evidence in `docs/analysis/`:**
   - **K-1:** type-o note labels are unreliable; the tax charge 4,697,329,586,452
     rial exists at `source_1404.xlsx` row 121669 (mislabeled note 13). Six
     closing-only type-o rows violate C-01. Mapping defaults to account code+name.
   - **K-2:** the 6/7 ±1–2 M gap is a **display-line rounding policy** (half-up per
     note line, then sum), not a source defect. COGS rounds exact at row level;
     SG&A requires the 11 nature lines (raw-row rounding is wrong).
   - **K-3:** the 8/9 ±1,111,554 M gap is a **statement-level reclassification**
     (official IS column 11), requiring an adjustment layer, not a mapping change.
   - **K-4:** two numberings (internal vs printed); the map is pack data.
   - **K-5:** only 20 numeric ledger labels exist; notes 1–4, 7, 23–29 and budget
     are derived/manual/budget, not ledger.
4. **Decision rules (Booklet 3 §8) are binding** (the booklet's §0.1 mis-references
   them as "§9"; the rules are in §8). Highlights: pack mapping wins over ledger
   label (rule 7); type-o rows not auto-approved (rule 8); half-up per display line
   (rule 9); official layout governs display sign, stored value unchanged (rule 10);
   non-ledger data only via documented manual input, no estimation, undetermined
   cells block approval (rule 11); `#REF!` = absent, not zero (rule 13); budget pack
   off by default (rule 14); Persian digits display-only, ASCII storage (rule 15);
   most-conservative option + ADR for any other ambiguity (rule 16).
5. **Phase-order resolution (rule 16).** B1-02 (rounding) and B1-03 (adjustment
   layer) are P0, but the 6/7 split and nature-line grouping need pack data
   (B1-01, nominally P1). Resolution: B1-02/B1-03 implement the **generic
   mechanisms**; the company-specific split/reclass/type-o rules are authored as
   **pack/DB data** (never source code) and a minimal pack loader is pulled forward
   as a P0 prerequisite. P0 acceptance (IS 6/6 for 1404) is measured by the golden
   matrix, with any residual recorded one-by-one, never hidden by tolerance.
6. **Restatement is owner input.** The ledger 1403 rows are as-reported; the
   +174,783,840 M restatement exists only in the official workbook. RestatementSet
   (note 22) requires documented, two-person-approved adjustments (rule 11).

## Consequences

- New work orders A1-01…04 (this PR), then the golden tool (D1-02/T1-01), then
  B1-02/B1-03 with pack data. `docs/analysis/` holds the A1 forensic foundation.
- The golden extractor records `#REF!` as REF_ERROR and emits printed note numbers
  + table ids, never sheet names.
- No source code carries company names, account codes, or headings; an automated
  grep test enforces this (B1-01).
- Publication (tag/release/experiment branch/second-company Shadow Run/signature)
  remains owner-only (ADR-037).
