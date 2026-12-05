# A1-04 — Data Requirements Matrix (per note table)

> Role: A1. Source codes (booklet §3): **L** ledger, **D** derived from other
> statements/notes, **M** documented manual input, **B** budget pack, **X** text
> library. "Form" = the manual-input form B1-09 must provide. A cell with no
> ledger source is «تعیین‌نشده» until its input exists (booklet §8 rule 11).
>
> **Q0-2 correction (booklet 3.1 §0.1):** the Source column below is refined by
> queried evidence in [`UNDERIVABLE_CELLS.md`](UNDERIVABLE_CELLS.md). Every item
> marked M/B/X was queried against both the ledger and the official workbook;
> the per-group witness is in the «Q0-2 query witnesses» section. **No disclosed
> note cell is truly underivable (U) from the provided files** — the non-ledger
> items are official-present (O), owner-gated in real mode (the official workbook
> is the answer key, so real-mode approval rejects `official_workbook_fixture`
> provenance; the owner re-supplies via `ManualInput`). The earlier blanket
> "owner boundary" claim is retracted.

| Note | Table | Source | Ledger part | Non-ledger part / Form |
|---|---|---|---|---|
| 1 | company/activity/headcount | X+M+L | — | CompanyProfile, HeadcountInput (HR counts not in ledger) |
| 2 | new standards | X | — | standards library (version + effective date) |
| 3 | policies (3-1…3-11) | X+M | — | policy library + depreciation-rate table (pack); FX monetary balances (FxPositionInput) |
| 4 | judgements/estimates | M | — | structured free text |
| 5 | revenue + m³ | L+M | amount (label 5, 12 rows) | **VolumeImport** (province, m³, amount); province split not in ledger |
| 6 | COGS by nature | L | label 6 / kol 71 | nature-line grouping (pack); row-level rounding |
| 7 | SG&A by nature | L | label 6 / kol 81 | nature-line grouping (pack); overhead/project allocation shares (M) |
| 8 | other income | L+D | label 8 | statement reclass +1,111,554 (adjustment layer) |
| 9 | non-operating | L+D | label 9 | statement reclass −1,111,554; type-o ±10T pair |
| 10-a | PPE roll-forward | L+M | balances + turnover | **MovementInput** (transfer / received-from-NIGC movement types) |
| 10-b | insurance coverage | M | — | insured-asset table |
| 10-c | projects in progress | L+M | WIP balances | **ProjectList** (% complete, forecast dates) |
| 10-d | contractors | L | T-level counterparty | RelatedPartyRegistry (pack) |
| 10-e | capital items in warehouse | L | region codes 70–89 | — |
| 11 | intangibles roll-forward | L | label 11 | MovementInput |
| 12 | receivables (current/long-term) | L | labels 12-1/12-2 + T-levels | RelatedPartyRegistry; current-portion netting |
| 13 | prepayments + VAT roll-forward | L | label 13 | exclude type-o tax row 121669 (K-1) |
| 14 | inventories | L | label 14 | — |
| 15 | cash | L | label 15 | — |
| 16 | capital + shareholders | L+X+M | label 16/17-1/17-2 | shareholder table (M); legal text (X) |
| 17 | legal reserve | L+X | label 18 | legal text (X, articles 140/238) |
| 18 | payables (current/long-term) | L | labels 19-1/19-2 + T-levels | RelatedPartyRegistry; current-portion netting |
| 19 | benefits provision roll-forward | L+M | label 20 | actuarial estimate narrative (M); type-o ±20.9T pair |
| 20-1 | tax provision roll-forward | L+D | label 21 + type-o 121669 | derived charge |
| 20-2 | multi-year tax status | M | — | **TaxStatusInput** (1388–1401 assessed table) |
| 20-3 | IS tax charge | D | — | derived = closing − opening + paid (rounded) |
| 21 | advances received + dividends payable | L+M | label 22 | dividends-payable roll-forward (M, prior-year correction) |
| 22 | error correction / restatement | M | — | **RestatementSet** (approved adjustments, two-person sign-off); NOT in ledger |
| 23 | ops cash reconciliation | D | — | derived from two-year BS deltas + IS |
| 24 | non-cash transactions | M+D | — | documented items (e.g. assets received from NIGC) |
| 25 | capital & risk (credit/liquidity) | D+M | derived from 12/18/20 | maturity buckets (M) |
| 26 | FX position | M | — | **FxPositionInput** (currency, amount, rate, source) |
| 27 | related parties | L+M | T-levels + labels | RelatedPartyRegistry (pack) |
| 28 | contingencies/commitments | M | — | documented manual input |
| 29 | post-balance-sheet events | M | — | documented manual input or "none" |
| other | budget vs actual / justification / sources-uses | B+D+M | actual from engine | **BudgetPack** (optional, off by default) |

## Key consequences for the build order

1. **Pure-ledger notes** (amounts): 6, 7 (after split), 12, 13, 14, 15, 18, 21 — B1-05/06/07.
2. **Derived notes**: 20-3, 23, 25 — need rounded balances first (B1-08).
3. **Manual-input notes**: 1, 3, 4, 5(m³), 10-b/c, 16, 19, 20-2, 22, 24, 26, 28, 29 — need B1-09 forms before they can be produced; until then «تعیین‌نشده» blocks approval.
4. **Restatement (22) is official-present (O), owner-gated in real mode** — not "underivable": the ledger 1403 rows are as-reported (no adjustment column), but the restatement is printed in the official EQ sheet («اصلاح اشتباهات (یادداشت 22)», «زیان خالص تجدید ارائه شده 1403»). Q2 imports it as an official fixture (golden/demo); real-mode approval rejects that provenance, so the owner supplies an approved `RestatementSet`.
5. **Budget pack** is optional (soe-budget), off by default, no core effect; its figures are nonetheless printed in official sheets `36-37`/`38` (O, not U).

## Q0-2 query witnesses (per M/B/X group)

> Read-only queries; full method + ledger-schema witness in
> [`UNDERIVABLE_CELLS.md`](UNDERIVABLE_CELLS.md). Class: **L** ledger-derivable,
> **O** official-present (owner-gated in real mode), **U** truly underivable
> (absent from both). **U is empty among disclosed cells.**

| Group | Ledger query | Official witness (sheet · row/col) | Class |
|---|---|---|---|
| 1 headcount | no HR column in `Source` (26-col financial schema) | `6` r16–19 (3867/327/162/1108) | O |
| 5 volume m³ | note 5 = rial amounts only | `10` c7 (245,966,531,777 m³ …) | O |
| 5 amount | label 5, 12 rows ✓ | `10` c9 | L |
| 10-c project % | WIP balances, no %-complete | `16` (10-10) c9 «درصد تکمیل» | O |
| 20-2 tax status | provision balances, no assessed table | `28` r13–21 (1388/1389/1390 …) | O |
| 22 restatement | 1403 as-reported, no adjustment | `حقوق مالکان` r7/r11/r12 | O |
| 26 FX effect | FX balances, not translation line | `جريان هاي نقدي` r21 (12,556) | O |
| 28 contingencies | no contingency table | `35` (note 28) | O |
| 29 events | no events table | `35` r24/r26 («هیچ …») | O |
| B budget | no budget column | `36-37`/`38` «بودجه مصوب/اصلاحی» | O |
| 16 shareholders | capital amount ✓; no registry | `6` r6/r8 (NIGC 100%); capital 20,000,000 (L) | L+O |
| 2/3/4 standards/policies/judgements | no text library | `6`/`7` narratives | O |
| 6/7/12/13/14/15/18/21 amounts | label/kol aggregation ✓ | matches official (Q0-1, NOTE_CATALOG_VERIFICATION) | L |
