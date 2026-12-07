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
| **18-1-2 / 18-1-3** party tables | 25, 26 | **CORRECTED — the accounts are present.** An earlier probe looked for `22200000000860` in the «حساب» column and reported "absent". The customer codes live in **T2_CODE** (column 14), not «حساب». Under note `12-1` the ledger carries all 23 codes of 18-1-2 and all 20 of 18-1-3. Summing `statement_balance` × −1 per code reproduces **29/40** and **32/40** cells; selecting only the AccountId whose net is the real exposure reaches **37/40** for 18-1-3. See "Per-counterparty notes" below. |
| **10-13 warehouse** | 18 | region labels match but values do not (ledger transit 74,560 vs printed 306,865) | Region-by-region inventory needs the owner's regional schedule. |
| **20-1 tax rollforward** | 28 | ledger note `21` summary rows give comparative 4,285,509 and current 8,833,412 exactly; their movement fields are blank/zero | **Narrowed after the 20-2 audit:** AccountId `388519` also has note `13` rows with nonzero movements. Only the note `21` summary lacks a movement split; absence across the account is NOT proven. A VAT-to-income-tax bridge and assessment-year mapping remain unestablished. See [cell witness](TAX_GRID_20_2.md). |
| **25-5 liquidity** | 32 | totals are exact from other notes (145,241,976 / 630,414,220 / 8,833,412 / 784,489,608) | The *time buckets* (عندالمطالبه … بیشتر از ۵ سال) are an owner ageing analysis; no ageing column exists. |
| **1, 2, 3, 5-1, 10-10** | 6, 7, 9, 11, 16 | narrative / headcount / m³ / completion-% | No such column in the 26-column ledger schema (Witness 1 of `UNDERIVABLE_CELLS.md`). |

## Consequence

The ledgers supply **the value of every balance-basis note line** and **none of
the presentation splits that are not balances** (cost nature regrouping, period
movements, ageing buckets, per-counterparty group views). Where a split is
supplied as pack data (ADR-045 `display_group`, the Q10 `golden_note_layouts`
`residual` policy), the engine reproduces the workbook exactly; where it is not
in the file, no engine change can invent it, and the note stays **O**.

## Per-counterparty notes (18-1-2 / 18-1-3) — corrected probe

**A earlier statement in this file was wrong and is retracted.** It claimed the
counterparty accounts were "absent from the ledger entirely (0 of 23 present for
either year)". They are present. The probe searched the «حساب» column for
`22200000000860`; the customer codes live in **T2_CODE** (column 14). Re-queried
correctly, under note `12-1` the ledger carries:

- all **23** codes printed on sheet `25` (18-1-2, gas/pipeline companies),
- all **20** codes printed on sheet `26` (18-1-3, "other companies").

### Independent A04 reprobe supersedes the historical residual claims

The reproducible [86-cell report](COUNTERPARTY_REPROBE_1404.md) explicitly queries
source note `12-1`, year, T2_CODE (N), statement balance (Z) grouped by AccountId
(J). Current is target G; comparative is I. Missing source is **None**, not zero.
All candidates round once per cell, half-up to MR; no global residual allocation.

| Candidate (analytical, NOT an approved pack rule) | Sheet 25 | Sheet 26 |
|---|---:|---:|
| A: negate sum of all account totals | 29/46 | 32/40 |
| B: negate minimum account total | 38/46 | 35/40 |
| C: negate sum of negative account totals | 42/46 | 37/40 |

The old text did not define its account-selection/rounding algorithm precisely
and attributed the three remaining sheet-26 cells to codes …158414, …158402,
…158695. **Those coordinates are not independently reproduced and that residual
claim is withdrawn.** Under the fully specified candidate C, the remaining cells
are instead:

| Cell | Year | T2_CODE | Official MR | Candidate C MR | Evidence |
|---|---:|---|---:|---:|---|
| 26!I17 | 1403 | 22300000158431 | 1062 | 1063 | account 158360 raw −1,062,918,728 rial |
| 26!G24 | 1404 | 22300000158696 | 33 | 32 | account 158360 raw −32,372,665 rial |
| 26!I22 | 1403 | 22300000158698 | 0 | MISSING | no matching source under this query |

A zero-filled missing group would incorrectly score 38/40 instead of 37/40.
For sheet 25, candidate C's 42/46 is also not a safe publication rule: at G10 it
counts both the main negative exposure and the negative half of an offsetting
pair (−48,075,000,000 / +48,075,000,000), yielding 526,161 instead of 478,086.
The other three differences are G23 (969 vs 970), G24 (343 vs 344) and I30
(298 vs 296). No per-cell rounding override is justified merely by parity.

### Decision

The dimension is present; broad source-absence claims remain rejected. The engine
can group by detail code, but **no layout is published for sheets 25/26** without
a documented account-selection/netting basis and missing/rounding/subtotal
policy. The generated report exposes raw account totals for each cell; its
hypotheses are not engine output and do not increment derived-cell counters.
Baseline matrix independently reproduced in a separate checkout: 1009/3485
(الف), 1032/5357 (ب), tested current statement cells 28/28; no denominator change.

## Note 6 (sheet 12) — «تسهیم هزینه‌ها» is a straight ledger read

Sheet 12 prints the absorbed-cost sharing note: 13 lines plus an all-in total.
The ledger carries the printed lines *themselves*, as note-6 rows whose
`T2_CODE` is `2140xxx` and whose `T2_NAME` is «تسهیم هزینه‌های <nature>»
(general account `kol` 71). This is not a derived allocation — it is a rename.

| printed row | printed label | ledger `T2_CODE` |
|---|---|---|
| 10 | حقوق دستمزد و مزایا | `2140011` |
| 11 | استهلاک | `2140028` |
| 12 | سوخت | — (no ledger code; prints 0) |
| 13 | پاداش سنوات و هزینه‌های رفاهی | `2140022` + `2140017` |
| 14 | حمل و نقل | `2140016` |
| 15 | اجاره، آب، برق و مخابرات | `2140013` |
| 16 | ضایعات گاز | — (prints 0) |
| 17 | خدمات دریافتی | `2140018` |
| 18 | کالای مصرفی | `2140012` |
| 19 | آموزش کارکنان | `2140014` |
| 20 | بیمه تأسیسات | `2140020` |
| 21 | سایر | `2140019` + `2140021` |

### Column layout

The sheet is a two-column sharing statement: `col 7` carries the wage line and
the wage subtotal, `col 9` carries every other nature, and `col 11` repeats both
(the row total). `col 5` and `col 13` print zero on every body row — the prior
year column is blank **by policy**, because the note shares costs within one
year only. A leaf therefore names its columns explicitly:

```json
{"row": 10, "codes": ["2140011"],
 "cols": {"5": "zero", "7": "current", "9": "zero", "11": "current", "13": "zero"}}
```

Two codes per row occur where the printed label folds natures: row 13 is
`2140022` (پاداش سنوات) plus `2140017` (اداری تشکیلاتی), row 21 is `2140019`
(سایر هزینه‌ها) plus `2140021` (کارمزد بانکی). Both leaves use the `codes` list.

### Result

**66 of 72 printed cells in cols 5/7/9/11/13 are exact.** The six that are not:

* `R6C5 = 1404` and `R6C13 = 1403` are the year header row, not amounts.
* `R14` prints 12,111,416 where the ledger's exact 12,111,416.857823 half-up
  rounds to 12,111,417. The workbook **floors** this one line.
* The two column totals inherit that unit: `R22C9` prints 199,942,264 against
  199,942,265 and `R22C11` prints 245,897,444 against 245,897,446.

The 1-unit gap on row 14 is not recoverable from the ledger: the exact figure is
the ledger's own and the printed one is one rial lower. That is a rounding
disagreement in the workbook, not a missing mapping, and it is recorded here
rather than papered over with a special case.

### Matrix effect

Sheet 12 goes from 0 matched cells to 66, moving the 1404 headline from
**943/3485 (الف) · 966/5357 (ب)** to **1009/3485 · 1032/5357**.

## Note 10-10 (sheet 16) — needs a project dimension the ledger does not carry

Sheet 16 lists «صورت ریز پروژه‌های طرح بهینه‌سازی تاسیسات» as 10 column pairs:
completion percentage and accumulated expenditure for each of 1404/1403/1402/
1401/1400, with a project number per line (32,418,012; 32,419,202; …) and a
per-region breakdown.

The source ledger has 27 columns: `یادداشت کل`, `شرح کل`, `یادداشت جزء`,
`جاری/سرمایه‌ای`, `حساب`, `نوع`, `year`, `kol`, `KOL_NAME`, `AccountId`,
`ACCOUNT_NAME`, `T1…T4` code/name, `OPENING`, `Debit`, `Credit`,
`PERIODTURNOVER`, `CLOSING`, `طبقه‌بندی`, `مانده صورت مالی`. **None of them is a
project number.** Checking directly: `T4_CODE` holds 63 distinct values, all of
them account codes (`4301`, `4302`, `440301`, …), and `32418012` — the first
project number printed on the sheet — appears nowhere in the ledger.

The 233 rial-scale cells on this sheet are therefore owner input: the project
register (project id → region → cost centre → completion %) is a workbook the
general ledger does not include. No layout was attempted.

## Reporting artefact: rial-duplicate classification is column-wide

`rial_columns()` drops a column from headline (الف) when **any** cell in it is
rial-scale. That is sound for the sheets it was designed for, where a printed
million-rial column sits beside its raw-rial companion, but it over-reaches on
this workbook: 70 columns hold both scales, 1,703 cells in total.

Sheet 28 is the clean example. Rows 7–11 (the tax roll-forward) print million
rial in columns 11 and 13; rows 20–21 of the *same* columns print rial
(`121,229,170,094`). The roll-forward fixture reproduces all 10 of its cells
exactly, yet the per-sheet table showed `0` because the column had been dropped
from (الف).

The table now reports both `Matched الف` and `Matched ب`. The headline denominator
is deliberately left alone: re-cutting the drop rule to a per-cell test would add
779 cells to (الف) and would be changing the goalposts rather than meeting them.
The honest reading is that the current per-sheet `%` column understates several
sheets (28 shows 0.0 % الف against 3.9 % ب; 34 shows 41.7 % ب against 89.4 % الف).

## Notes 7, 5-1, 12-1 sub-table and 10-10 sub-table — what the ledger actually holds

A census of the 1404 ledger by «یادداشت کل» settles which printed sheets can be
built at all. The file carries **24 distinct note codes**:

```
6(37539)  12-1(28977)  19-1(25121)  10(14899)  ''(8192)  12-2(7815)
-(3910)   13(3657)     15(407)      14(385)    22(174)   11(65)
20(47)     9(30)       #N/A(20)     8(14)      --(13)    19-2(7)
5(5)       21(1)       17-1(1)      17-2(1)    16(1)     18(1)
```

Any sheet whose printed note code is absent from that list cannot be built from
the ledger by any layout, because there are no rows to group.

### Note 7 (sheet 13) — «هزینه‌های فروش، اداری و عمومی»

**`7` is not in the census.** Sheet 13 prints eleven cost natures (`2111` حقوق,
`2128` استهلاک, `2118` خدمات دریافتی, …) in two columns: **هزینه کل** 133,407,326
and **سهم هزینه‌های سربار و دستمزد مستقیم تولید** 123,355,486. That second
column is an internal cost-allocation split (overhead vs direct labour) that the
general ledger does not carry at all.

Note 6 on the same nature codes *is* in the ledger — but note 6 is «تسهیم
هزینه‌ها» (the absorbed share) and its total is 245,897,444, while this sheet's
«هزینه کل» column totals 133,407,326 and its overhead-share column totals
123,355,486. Those three numbers have no simple relation to each other
(245,897,444 − 123,355,486 = 122,541,958; 133,407,326 + 123,355,486 = 256,762,812),
so note 6 cannot be repurposed into either column. Checked numerically rather
than assumed; no layout was attempted.

### Note 5-1 (sheet 11) — revenue by provincial gas company

**Zero rows carry note `5-1`.** Note `5` has only 12 rows in the whole year —
the aggregate revenue accounts (`4301` گاز خام, `4302` گاز متان, `4309` میعانات,
`4399` سایر خدمات). Sheet 11 needs a per-province breakdown with a provincial
code on each line (`803` تهران, `802` اصفهان, `801` خوزستان, …), and those codes
appear nowhere in the ledger: the codes actually present on note-5 rows are
`0`, `117001`, `117539`, `118901`, `4301`, `4302`, `4309`, `4399`, `618526`.
Owner input.

### Note 12-1 sub-table (sheet 20, rows 40–52) — the party table again

The receivable note's second half is the same per-counterparty table already
documented for sheets 25/26, printed with `22300000158xxx` account ids. It shows
the identical `AccountId` mirroring defect — row 40 books `…158424` against the
id `22300000158424` while row 41's *reference* column carries `…158439` for the
same company. Same conclusion: the selection rule is unstated, so it stays
unpublished.

### Note 10 (sheet 14) — the ledger's `10` is a cost sub-ledger, not the asset matrix

Sheet 14 is a 12-class × (cost / accumulated depreciation / book value) matrix
for two years, 648 numeric cells. The ledger's `10` rows (14,899 of them) are
**cost detail accounts** grouped under `211xxxx` (additions, repairs, rent,
utilities), not asset classes with opening/movement/closing cost and
depreciation. The existing `asset_matrices_1404.json` fixture reproduces 257 of
the 270 cells it declares; the 378 unbuilt cells are the **entire 1403-block
columns 45–77** plus the three capital-in-progress buckets (31, 33, 35) — a fixed
asset register the ledger does not contain.

## Note 27-3 (sheet 34) — the party balances really are in the ledger

This note has had the most tangled history in the project, so the result is worth
stating carefully.

**The counterparty dimension exists.** Unlike sheets 25/26 (where a `T2_CODE`
holds several `AccountId`s that net to zero), note 27-3's parties are carried as
**`T2_CODE` values of the form `2220000000xxxx`** — `…899` شرکت ملی گاز ایران,
`…841` شرکت گاز استان هرمزگان, `…829` شرکت پالایش گاز بیدبلند, and 38 more. They
appear on ledger notes `12-1` (receivable) and `19-1` (payable) for both years.

**The presentation rule, and how it was found.** Four candidate rules were scored
against the 41 printed party rows (82 receivable/payable cells):

| rule | score |
|---|---|
| net `12-1 + 19-1`, one signed column | 57 / 82 |
| gross both sides | 51 / 82 |
| dominant side only | 56 / 82 |
| **`12-1` signed; `19-1` only when `12-1` is empty** | **77 / 82** |

The winner is not a guess: it is the rule that fits nearly all the data, and it
says the workbook prints the receivable note's balance with its sign — a positive
balance in the «دریافتنی» column, a negative one in «پرداختنی» — falling back to
the payable note only where the receivable note carries nothing for that party.

**What the engine gained.** Three capabilities, all pack data rather than code
paths for one note:

* a leaf may set `"cols": {"4": "positive", "5": "negative", …}` so a signed
  ledger balance lands in the column its sign selects;
* a layout may set `"source_notes": ["12-1", "19-1"]` so one printed note draws
  from several ledger notes, and the mapped-account filter is skipped for such
  notes (their keys are counterparty codes, not mapped accounts);
* a leaf may set `"prefer_note": "12-1"` so the workbook's single-note
  presentation is reproduced instead of summing both notes.

**The honest scoreboard.** The layout emits 164 cells and the ledger reproduces
**154 of them (94 %)**. The ten that disagree:

| cell | ledger | printed | cause |
|---|---|---|---|
| R10 C5/C7 | −19,233,198 | −720,800,623 | national-gas balance is split across notes; the printed line takes a different slice |
| R24 C4/C6 | 91,479 | 91,471 | 8-unit difference in the Tehran provincial balance |
| R26 C5/C7 | −12,106 | −12,262 | 156-unit difference (Fars) |
| R33 C4/C6 | 3,055 | 1,982 | Markazi: ledger carries both notes, print shows one |
| R46 C5/C7 | −343 | −344 | 1-unit rounding (Golestan) |

**And it adds no coverage.** All 164 derived cells already sit inside the 262-cell
Q6 fixture, which its own `_comment` labels `TEST/DEMO only` and which transcribes
the workbook rather than deriving from it. So this work does **not** move the
matrix: previously those cells were "matched" by transcription; now 154 of them
are *independently reproduced from the ledger*, which is a stronger statement
about the same cells, not a larger one.

Making the derived value take precedence over the fixture was tried and
**reverted**: it drops the headline from 1009 to 999, because the fixture fills 98
cells the ledger path does not (totals across cols 6–9 and the prior-year block
16–21). Claiming the derived path whilst discarding those cells would be a
net loss dressed as a gain.
