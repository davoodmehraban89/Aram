# ADR-045 — Display-line grouping + rounding policy (Q0-1)

- Status: accepted
- Date: 2026-12-05
- Scope: product domain + statement build (rounding presentation). Implements
  booklet 3.1 Q0-1. Refines ADR-038/039 (display-line rounding) without changing
  ADR-033/034/035/037, protected data, or the ~1,500-line PR cap.

## Context

Booklet 3.1 §1 rejects a single rounding rule: across the official workbooks some
MR↔rial cell pairs are half-up only and some floor/truncation only. The mandated
policy is «گرد سطری + تخصیص باقی‌مانده» — round each display line half-up, then
allocate the integer residual so the printed lines sum to the printed total
(`domain.money.allocate_remainder`, largest remainder, already present).

The P0 baseline left IS note 7 (selling/general/administrative expenses) at ROUND:
the engine produced −62,814,142 while the official is −62,814,143. Forensics on
the canonical 1404 ledger (note 6, kol 81, year 1404, `statement_balance`) proved
why a single rule cannot reproduce it:

- exact rial sum = 62,814,141.756969 MR → round-of-sum = **62,814,142** (Δ−1);
- round-each-raw-row (37,486 rows) then sum = **62,814,740** (Δ+597);
- the official sheet "13" prints **11 nature-of-expense lines** whose
  individually half-up-rounded values sum to exactly **62,814,143**.

The 11 printed lines are *groups* of ledger rows, not single rows. The nature
identity is the 4-digit prefix of the `T2_CODE` (detail2) level — `2111` salaries,
`2118` services, `2128` depreciation, … — and the allocation control accounts
`21400XX` («تسهیم هزینه‌های …») net back into their nature line `21XX`. Netting
gross nature + allocation per group and rounding each group once reproduces 8 of
the 11 official lines exactly; the remaining 3 are a pure re-grouping within the
same total (ledger 2117+2122 = official «پاداش سنوات» + «تعهدات آتی کارکنان» =
46,173,128; ledger 2119+2121 = official «سایر» = 64,021). The sum of the rounded
group lines is 62,814,143 for 1404. The «یادداشت جزء» column does NOT split note 7
(one distinct value), and «طبقه بندی» is empty — the grouping must come from the
account hierarchy, supplied as pack data.

## Decision

1. **`domain/display_group.py` is the grouping mechanism.** A `DisplayGrouping`
   declares `level` (general/subsidiary/detail1..detail4), `prefix_length` (leading
   characters of that level's code forming the line key), and `aliases` (explicit
   full-code → line-key overrides for allocation netting). `parse_display_grouping`
   validates structure and raises `DisplayGroupError` on any defect (P-09, never a
   silent default). `key(code)` returns the alias if present, else the code prefix.
   Pure domain: no persistence, no financial guesswork.

2. **`statement_build` groups row-unit notes.** A note's `configuration_json` may
   carry `display_group`, valid only with `rounding_unit="row"`. For a grouped
   note the build accumulates exact signed rial per line key during the scan, then
   rounds each group's sum half-up once and sets the note total to the sum of those
   rounded lines (stored as whole million-rial, so the export round is a no-op).
   Ungrouped row-unit notes keep the existing per-ledger-row behavior; total-unit
   notes are unchanged. Drill-down lineage still reports unrounded source figures.

3. **The grouping is pack data, never guessed** (booklet §8 rule 11). `NoteSpec`
   gains an optional `display_group` field, validated through the same parser. The
   golden measurement carries it in `tools/golden_is_rules.json` (note 7, 1404 and
   1403: detail2 prefix 4 + the 14 `21400XX→21XX` aliases); `tools/golden_matrix.py`
   copies it into the note config. The production pack loader supersedes this
   measurement-side data in Q1+.

4. **Every official pair is tested.** `tools/official_rounding_pairs.py` extracts
   all structured MR↔rial column pairs from the three official workbooks (a rial
   column tracking an MR column within 2 MR across ≥3 rows), deduplicates by cell,
   and classifies each: HALF_UP (Δ0), RESIDUAL (Δ±1), ANOMALY (|Δ|≥2). The committed
   fixture `tests/golden/official_rounding_pairs.json` (1250 pairs) is exercised by
   `tests/test_rounding_policy_official.py`: every pair matches its class; all 179
   note-sheet 1404 pairs are |Δ|≤1 (zero anomalies in the acceptance year); the 6
   |Δ|≥2 anomalies are documented stale/contaminated source columns; and
   `allocate_remainder` is proven to reconcile any rial vector to its rounded total
   with each line within ±1 of its own half-up round.

## Consequences

- IS note 7 moves ROUND → MATCH. Golden matrix 1404: **21/5,357 → 22/5,357**
  (statement cells 21/28 → 22/28); **ROUND 0, SIGN_ONLY 0, VALUE_DIFF 0**. The 6
  remaining MISSING_ENGINE cells are cash-flow (Q4 scope), not rounding.
- The grouping mechanism is general and reused by the Q1 note-table engines; no
  company name, account code, or heading enters source code.
- 29 new tests (display-group parsing/validation/key, grouped build, alias netting,
  the real 1404 note-7 rial breakdown reproducing 62,814,143, and the official-pair
  policy + residual-allocation invariant). Existing statement/pack/money tests
  unchanged and green.
- The 1403 comparative note-7 total carried in the 1404 workbook (25,354,498) is a
  prior-year published figure; reconciling it against the 1403 ledger rows
  (25,354,499 by any single rounding) is a restatement/vintage matter handled in
  Q3, not a rounding-policy defect.

## Amendment (Q10) — `per_line`, a third residual policy, plus note isolation

Two defects surfaced when the note-table layouts were extended to notes 18-1,
12-1 and 12-2. Both were in the *measurement* path, not the mandated policy.

**1. Some official columns were filled cell by cell.** The `residual` key now
accepts a third value, **`per_line`**: each declared leaf keeps its own half-up
round and the printed lines are allowed to sum to whatever they sum to. Note 18-1
(sheet `24`) proves the necessity: it prints 58,654,446.996 as **58,654,447** and
1,027,747.255 as **1,027,747**, a pair that no residual-preserving policy can
reproduce (any such policy must move one of them by 1). Under `per_line` the
subtotal is **also** not the sum of the printed leaves: a derived row is the
half-up round of *its own* exact rial figure. Note 18-1 prints
90,386,404 + 3,236,728 + 4,799,247 = **98,422,379** on the lines and
**98,422,378** as their subtotal, because the subtotal's raw 98,422,378.231
rounds down. `largest_remainder` (the ADR default) and `largest_line` are
unchanged and remain the policy wherever the workbook is internally consistent.

Choices are **pack data per note** (`tools/golden_note_layouts.json`), never a
runtime fallback: a note keeps the mandated residual policy unless its own layout
declares otherwise. No note declares `per_line` without a cell-level witness.

**2. A note's rows must be isolated by the row's own note.** Five receivable
accounts carry both long-term loans (note 12-2) and a short-term employee balance
(12-1). Grouping the mapped accounts by detail-note label alone folded 12-2's
«سایر» (119,187) into 12-1's «سایر» (258,203) → 377,390. `_group_rial` now skips
rows whose own `یادداشت کل` names a different note; rows with a blank note column
are kept, so an optional column can never silently drop data.

Label resolution also learned the two source files' whitespace habits: equality
for row resolution ignores runs of whitespace and the Persian half-space, and a
prefix tie prefers the shortest candidate (a row printed «سایر» must resolve to
the group «سایر», not to «سایر مشتریان»).

**Result.** Note-table cells matched 867 → 915 (الف) and 890 → 938 (ب); headline
1404 **895 → 943 (الف)** and **918 → 966 (ب)**, statements 28/28 unchanged.
Sheets 22, 23, 27 and 29 match every cell they build; 24 reaches 19/37 and 20
reaches 17/126 with every
remaining gap a single-rial cell-fill choice or an owner-only split (see
`docs/analysis/NOTE_TABLE_DERIVABILITY.md`). 7 new tests cover `per_line`, the
derived-row rounding, whitespace labels, the prefix tie, and note isolation.
