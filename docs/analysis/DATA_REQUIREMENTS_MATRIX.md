# A1-04 — Data Requirements Matrix (per note table)

> Role: A1. Source codes (booklet §3): **L** ledger, **D** derived from other
> statements/notes, **M** documented manual input, **B** budget pack, **X** text
> library. "Form" = the manual-input form B1-09 must provide. A cell with no
> ledger source is «تعیین‌نشده» until its input exists (booklet §8 rule 11).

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
4. **Restatement (22) is owner input**, not derivable: the ledger 1403 rows are as-reported; the +174,783,840 M restatement exists only in the official workbook.
5. **Budget pack** is optional (soe-budget), off by default, no core effect.
