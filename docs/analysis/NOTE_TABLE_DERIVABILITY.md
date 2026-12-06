# Note-table derivability — what the ledger can and cannot supply

> Booklet 3.1 §0: no "owner boundary" claim without cell-level proof. This file
> records the read-only probes behind the Q10 note-table coverage work
> (1404 matrix **943 / 3485 (الف)** and **966 / 5357 (ب)**, up from
> 895 / 918). Every figure below came from `data/source_ledgers/source_1404.xlsx`
> sheet `Source` and `data/official_statements/financial_1404.xlsx`, both opened
> read-only. No source value changed; protected trees `data` `2ef8a512…` /
> `samples` `00aba54b…` untouched.

## The join key is the note column, not the account code

Earlier attempts failed because note-6's printed account codes (`2111`–`2128`)
looked like the join key. They are not: the ledger's «حساب» column holds internal
codes (396 distinct values, all `8xxx`; **zero** `21xx`). The ledger instead
carries **`یادداشت کل`** (whole-note, column 1) and **`یادداشت جزء`** (detail-note,
column 3) — the actual disclosure keys. 24 whole-note values exist:

| یادداشت کل | rows | statement balance (MR) | detail labels |
|---|---|---|---|
| 6 | 73,579 | 491,542,669 | 1 |
| 12-1 | 54,751 | 28,366,866 | 6 |
| 19-1 | 46,633 | −228,457,350 | 8 |
| 10 | 29,326 | 1,001,918,958 | 4 |
| 12-2 | 15,416 | 19,121,398 | 4 |
| 13 | 7,578 | 10,193,981 | 5 |
| 20 | 110 | −227,277,227 | 2 |
| 21 | 2 | −13,118,921 | 1 |

## Two findings that change every note-table measurement

**1. `year` must be filtered.** The workbook holds 1404 *and* 1403 rows in the
same sheet (131,282 / 121,616). Summing both years roughly doubles every figure.
The 1404 `statement balance` column resolves the value exactly once the year is
pinned.

**2. One account can feed two notes.** Five receivable accounts (`168112`,
`168160`, `168195`, `168227`, `178454`) carry **both** long-term loans (12-2) and
the short-term employee balance (12-1). Grouping a note's mapped accounts by
detail-note label alone therefore folds one note's balance into the other's
«سایر» line — 12-1 «سایر» printed 377,390 (= 258,203 + 119,187) instead of
258,203. The row's own `یادداشت کل` must isolate the group. Fixed in
`services/note_table_build.py::_group_rial` (`note=` filter; blank source notes
are kept, never silently dropped).

## Notes that now build from the ledger

| Printed note | Sheet | Ledger key | Cells matched | Result |
|---|---|---|---|---|
| 18-1 | 24 | `19-1` | 19 / 37 | **built this round** |
| 12-1 | 20 | `12-1` | 26 / 37 | **built this round** |
| 12-2 | 21 | `12-2` | 12 / 15 | already 100 % of its table |
| 13 | 22 | `13` | 46 / 46 | 100 % |
| 15 | 23 | `15` | 6 / 6 | 100 % |
| 19 | 27 | `20` | 6 / 6 | 100 % |
| 21 | 29 | `22` | 8 / 8 | 100 % |

Note 18-1 is the cleanest witness: **every** leaf and subtotal is exact, even the
145,241,976,038,754-rial total. Its only parity gaps are single-rial rounding
choices — the official column was filled cell by cell (`residual: per_line`),
because it prints 58,654,446.996 as 58,654,447 *and* 1,027,747.255 as 1,027,747,
which no residual-preserving policy can reproduce. Its **subtotals are also not
the sum of their printed leaves**: 90,386,404 + 3,236,728 + 4,799,247 =
98,422,379 on the lines, 98,422,238 for the raw sum — the workbook prints
98,422,378, the half-up round of the subtotal's own 98,422,378.231. Both
behaviours are now expressed as pack data (`residual: per_line`) and covered by
`tests/test_note_table_build.py::TestPerLineRounding`.

## Notes that stay owner-gated (O) — with the query that proves it

These were re-queried after the `year` fix; the label sets match, the *values*
do not, so the ledger is not the source.

| Note | Sheet | Query → result | Why it cannot be built |
|---|---|---|---|
| **6** cost of gas sold | 12 | ledger note `6`, year 1404, `statement balance` = **308,711,588 MR**; official total 245,897,444 | The ledger note aggregates *cost of sales + administrative & general* (491.5 bn gross across both years). `split_by_kol {"6": {"71": "6", "81": "7"}}` splits it into kol 71 = 403,374,028 and kol 81 = 88,168,641, still ≠ 245,897,444. kol 71 is 11 lines of «تسهیم هزینه‌های …» (allocation *to* other units, 121–125 bn each), the negation of the printed nature lines. The printed 13 lines are a nature-of-expense regrouping the file does not carry. |
| **7** SG&A | 13 | one detail label; ADR-045 already builds its **total** | Split needs `T2_CODE` 4-digit prefixes + 14 `21400XX→21XX` aliases — pack data, not in the file. |
| **18-2 / 19-1 rollforward** | 27 | notes `19-2`, `20` opening/closing exact (630,414,220 / 98,334,024 / 34,744,097) | The *movement* lines («پرداخت شده طی سال», «ذخیره تأمین شده») differ: ledger note 20 debit 1,286,287 vs printed 15,608,067. |
| **18-1-2 / 18-1-3** party tables | 25, 26 | accounts `22200000000801`…`22200000000864`, `22300000158394`… — **absent from the ledger entirely** (0 of 23 present for either year) | Per-counterparty claims are a group-consolidation view, not this company's books. |
| **10-13 warehouse** | 18 | region labels match but values do not (ledger transit 74,560 vs printed 306,865) | Region-by-region inventory needs the owner's regional schedule. |
| **20-1 tax rollforward** | 28 | ledger note `21` gives beginning 4,285,509 and ending 8,833,412 exactly, but its Debit/Credit/PERIODTURNOVER cells are all 0 | The provision accounts carry only a balance; the «پرداخت طی سال» and «ذخیره سال جاری» split is not recorded. |
| **25-5 liquidity** | 32 | totals are exact from other notes (145,241,976 / 630,414,220 / 8,833,412 / 784,489,608) | The *time buckets* (عندالمطالبه … بیشتر از ۵ سال) are an owner ageing analysis; no ageing column exists. |
| **1, 2, 3, 5-1, 10-10** | 6, 7, 9, 11, 16 | narrative / headcount / m³ / completion-% | No such column in the 26-column ledger schema (Witness 1 of `UNDERIVABLE_CELLS.md`). |

## Consequence

The ledgers supply **the value of every balance-basis note line** and **none of
the presentation splits that are not balances** (cost nature regrouping, period
movements, ageing buckets, per-counterparty group views). Where a split is
supplied as pack data (ADR-045 `display_group`, the Q10 `golden_note_layouts`
`residual` policy), the engine reproduces the workbook exactly; where it is not
in the file, no engine change can invent it, and the note stays **O**.
