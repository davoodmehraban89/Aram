# Q0-2 — Underivable-cell proof (cell-by-cell, with queries)

> Role: A1. Booklet 3.1 §0.1: **no "owner boundary" claim is permitted unless this
> file proves, cell-by-cell with a query, that the source is in neither the ledger
> nor the official files.** This document retracts the earlier blanket claim
> (generalized from note 5) and replaces it with queried evidence. Read-only; no
> source value changed. Protected trees `data` `2ef8a512…` / `samples` `00aba54b…`.

## Classification

For every non-ledger data item the matrix marks **M** (documented manual input),
**B** (budget) or **X** (text), a query is run against both source families:

- **L — ledger-derivable**: the value comes from the company's books. Not an owner
  boundary; the engine computes it (Q1).
- **O — official-present**: the value is printed in the official workbook but is
  not in the ledger. It is therefore **not absent from the official files**. Q2
  imports it as an `official_workbook_fixture` for golden/demo only; **real-mode
  year approval rejects that provenance** (ADR-043), so the owner must re-supply it
  through a two-person-approved `ManualInput`. This is *owner-gated in real mode*,
  which is a different statement from *underivable from the files*.
- **U — truly underivable**: the source is in **neither** the ledger **nor** the
  official workbook. Only these cells are a genuine owner boundary.

## Witness 1 — the ledger is purely financial (schema query)

Query: `openpyxl` read of `data/source_ledgers/source_1404.xlsx`, sheet `Source`,
header row 2. The 26 columns are:

```
یادداشت کل | شرح کل | یادداشت جزء | جاری/سرمایه‌ای | حساب | نوع | year | kol |
KOL_NAME | AccountId | ACCOUNT_NAME | T1_CODE | T1_NAME | T2_CODE | T2_NAME |
T3_CODE | T3_NAME | T4_CODE | T4_NAME | OPENING | Debit | Credit |
PERIODTURNOVER | CLOSING | طبقه بندی | مانده صورت مالی
```

Every column is an account code/name or a rial amount. **There is no headcount,
gas-volume, shareholder-registry, project-completion, tax-assessment-status,
restatement-adjustment, narrative, or budget column.** The ledger therefore
cannot supply those items by construction — but that alone does not make them
underivable, because the official workbook may print them (Witness 2).

## Witness 2 — per-item queries (ledger ✗ / official ✓)

| Item (note) | Ledger query → result | Official query → cell witness | Class | Real-mode source |
|---|---|---|---|---|
| Headcount (1-3) | no HR column in `Source` schema → ✗ | `financial_1404.xlsx` sheet `6` r16–19: رسمی 3867 / قراردادی 327 / کارگر 162 / مستقیم 1108 (1404); 3881/315/150/1129 (1403) | **O** | ManualInput (HR) |
| Gas volume m³ (5) | ledger note 5 carries rial amounts only, no m³ → ✗ | sheet `10` c7 (حجم گاز متر مکعب): 245,966,531,777 / 2,738,126,000 / 24,220,704,829 / 16,619,757,616; c9 amounts | **O** | VolumeImport |
| Revenue amount (5) | ledger label 5, 12 rows → ✓ | sheet `10` c9 = 216,696,514 / 2,412,290 / 9,346,876 / 14,642,006 | **L** | engine |
| Project % complete (10-c) | WIP balances in ledger, no %-complete column → ✗ | sheet `16` (10-10) c9 «درصد تکمیل»: 100 / 0 per project code | **O** | ProjectList |
| Tax assessment status (20-2) | ledger has provision balances, no 1388–1401 assessed table → ✗ | sheet `28` r13 «20-2- خلاصه وضعیت مالیات»: r19–21 years 1388/1389/1390, سود ابرازی / درآمد مشمول | **O** | TaxStatusInput |
| Restatement / error correction (22) | ledger 1403 rows are as-reported, no restatement adjustment → ✗ | sheet `حقوق مالکان` r7/r11 «اصلاح اشتباهات (یادداشت 22)», r12 «زیان خالص تجدید ارائه شده 1403» | **O** | RestatementSet |
| FX effect (26 / CF) | ledger FX accounts give balances, not the translation-effect line → ✗ | sheet `جريان هاي نقدي` r21 «تاثیر تغییرات نرخ ارز» = 12,556 | **O** | FxPositionInput |
| Post-balance-sheet events (29) | no events table in ledger → ✗ | sheet `35` r24 «29- رویدادهای پس از تاریخ…», r26 «…هیچ …» (none disclosed) | **O** | ManualInput / "none" |
| Contingencies / commitments (28) | no contingency table in ledger → ✗ | sheet `35` (note 28) narrative + amounts | **O** | ManualInput |
| Budget vs actual (B) | no budget column in ledger → ✗ | sheets `36-37` / `38` «گزارش تطبيق عملكرد با بودجه مصوب»: بودجه مصوب / اصلاحی per line | **O** | BudgetPack (optional, off) |
| Shareholder identity (16) | capital amount in ledger (label 16/17); no registry → ✗ (amount ✓) | sheet `6` r6/r8: wholly-owned subsidiary of شرکت ملی گاز ایران (NIGC); capital 20,000,000 from ledger | **L+O** | engine (amount) + ManualInput (identity) |
| Policies / standards / judgements (2,3,4) | no text library in ledger → ✗ | sheets `6`/`7` (استانداردها), policy narratives printed | **O** | text library + ManualInput |

## Conclusion — the truly-underivable set (U)

**Among the disclosed note cells, U is empty.** Every non-ledger item the matrix
marked M/B/X is printed in the official workbook (Witness 2), so none is absent
from *both* source families. The earlier blanket statement that these notes are
an "owner boundary / not derivable from the provided files" is **retracted**:

- Notes **6, 7, 12, 13, 14, 15, 18, 21** amounts are **L** (ledger-derivable;
  verified in `NOTE_CATALOG_VERIFICATION.md` and Q0-1: note 13 = 6,839,535 exact,
  note 14 exact, note 15 bank Δ1 rounding, note 7 = 62,814,143 via nature grouping).
- The remaining non-ledger items are **O** (official-present), not U.

The genuine owner gate is a **real-mode provenance rule**, not file absence: the
official workbook is the *answer key* for the golden comparison, so it is not a
valid production source. Q2 imports O-cells as `official_workbook_fixture` for
golden/demo only, and real-mode year approval **rejects** that provenance
(ADR-043) — the owner must re-supply each O-cell via a two-person-approved
`ManualInput`. A cell with no approved input stays «تعیین‌نشده» and blocks
approval (booklet §8 rule 11/13); it is never silently zero.

The only data with no representation in either family is an **optional budget
pack the owner chooses not to load** (off by default) — and even that is printed
in official sheets `36-37`/`38` when disclosed. No core note cell is truly
underivable from the provided files.

## Consequence for the build order

1. Q1 builds the **L** note tables from the ledger (no owner input needed).
2. Q2 imports the **O** cells as official fixtures (golden/demo) and wires the
   real-mode provenance rejection; the owner supplies them via `ManualInput` for
   a real year.
3. No "owner boundary" claim may cite this document for an **O** cell as if it
   were **U**; the correct statement is "official-present, owner-gated in real
   mode." `DATA_REQUIREMENTS_MATRIX.md` carries the query witness per M group.

## Witness Q7 — headcount (note 1-3) and tax disputes (note 28-1) are O, not U

Query 1 (ledger schema, `data/source_ledgers/source_1404.xlsx` sheet `Source`
header row 2): the 26 columns are account codes/names and rial amounts only
(Witness 1 above). **There is no headcount column and no tax-assessment/dispute
column.** A scan of every `T1_NAME`/`T2_NAME`/`ACCOUNT_NAME` for «کارمند»,
«کارگر», «نفر», «حقوق» (salary tax assessment), «ارزش افزوده» (VAT dispute),
«جرائم» (fines) returns no headcount or dispute-breakdown field — the ledger
carries only the aggregated tax-payable balance (note 20-1), not the per-year
assessment/dispute split.

Query 2 (official workbook `data/official_statements/financial_1404.xlsx`):

- **Note 1-3 headcount, sheet `6`** — printed per category, both years:
  R17 کارمند رسمی 3867 | 3881; R18 قراردادی/پیمانی 327 | 315; R19 کارگر رسمی
  162 | 150; R20 قرارداد مستقیم 1108 | 1129; R21 جمع 5464 | 5475 (= Σcategories,
  identity PASS); R22 ارکان ثالث 5479 | 5262. These 16 cells are **present in the
  official workbook** but absent from the ledger → **O** (owner-gated in real mode).
- **Note 28-1 tax disputes, sheet `35`** — printed per year × tax type:
  R15 1400, R16 1401, R17 1402, R18 1403; columns حقوق/ارزش افزوده/تکلیفی/جرائم
  ماده 169/جرائم ماده 22/جمع. R19 جمع کل 49,046,774 (= Σrows, row total =
  Σcomponents, identities PASS). These 34 cells are **present in the official
  workbook** but the ledger has no dispute/assessment breakdown → **O**.

Conclusion: headcount and tax-dispute cells are **official-present (O)**, imported
as `official_workbook_fixture` (TEST/DEMO) by `tools/golden_disclosure_notes.py`
and scored by the matrix; real-mode `approve_year` rejects that provenance
(ADR-043), so the owner re-supplies them via two-person `ManualInput`. They are
**not** truly underivable (U); no blanket owner-boundary claim is made.

## Witness Q7b — PPE sub-notes 10-10 / 10-12 / 10-1…4 are O, not U

Query (ledger schema, Witness 1): no project-progress, completion-percentage,
estimated-operation-date, legal-ownership-status, or capital-prepayment-by-vendor
column exists. The ledger carries only aggregated rial balances per account.

Query (official workbook `financial_1404.xlsx`):

- **Note 10-10 project schedule, sheet `16`** (692 visible-MR / 1030 all cells):
  per-project rows print درصد تکمیل (completion %, float, e.g. R10 100 / R11 51.25),
  برآورد تاریخ بهره‌برداری (estimated operation date, text), and برآورد مخارج
  تکمیل (estimated completion cost). These are **owner project-management data**
  present in the official workbook but with no ledger representation → **O**.
- **Note 10-12 capital prepayments, sheet `17` R15+**: per-vendor prepayment
  balances (مپنا 2,819,887 | 1,652,393; …). The vendor-level capital-prepayment
  split is an owner presentation breakdown; the ledger holds only the aggregate
  prepayment balance → **O**.
- **Notes 10-1…10-4, sheet `15`**: narrative disclosures (PPE insurance coverage,
  receipts from NIGC, transfer descriptions) — text, classification **X/O**.

The two clean numeric PPE sub-notes that ARE tabulated with total identities —
**10-13 warehouse capital** (sheet 18, subtotal + transit = total 13,458,304) and
**10-11 legal ownership** (sheet 17, Σassets = 7,655,767) — are imported as
`official_workbook_fixture` (TEST/DEMO) by `tools/golden_ppe_subnotes.py` and scored
by the matrix; they remain **O** (owner-gated in real mode, ADR-043). The project
schedule (10-10) and prepayment (10-12) cells stay owner-supplied; no blanket
owner-boundary (U) claim is made for any of them.
