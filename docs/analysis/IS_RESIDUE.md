# A1-01 — IS Residue Forensics (notes 6, 7, 8, 9, 20-3)

> Role: A1 (Analyst, no product code). Booklet 3 §2 (K-1/K-2/K-3) + §4-2.
> Evidence: `data/source_ledgers/source_1404.xlsx` (sheet `Source`) and
> `data/official_statements/financial_1404.xlsx` (sheets `سودوزيان`, `13`, `28`).
> All amounts in **exact rial** unless marked M (million rial). Read-only; no source value changed.
> Reproduce: `/tmp/aram-venv/bin/python` + openpyxl; row numbers are 1-based Excel rows
> (title=row 1, header=row 2, data starts row 3).

## 0. Verdict summary

The 1404 income statement can reach **6/6** note matches, but only with four
distinct engine capabilities — none of which is a "source data defect":

| IS note | Official (M) | Current engine (M) | Root cause | Required capability |
|---|---|---|---|---|
| 5 revenue | 243,097,686 | 243,097,686 | — | already matches |
| 6 COGS | −245,897,444 | −308,711,588 (6+7 combined) | label 6 aggregates COGS+SG&A; sum-then-round | split kol71→6 + row-level rounding (B1-02/03) |
| 7 SG&A | −62,814,143 | missing | no note 7 in ledger labels/mapping | split kol81→7 + nature-line rounding (B1-02/03) |
| 8 other income | 1,543,514 | 431,960 | statement-level reclass +1,111,554 | adjustment layer (B1-03) |
| 9 non-operating | −10,601,182 | −9,489,628 | statement-level reclass −1,111,554 | adjustment layer (B1-03) |
| 20-3 tax | −4,697,329 | missing | type-o row mislabeled note 13; derived from rounded roll-forward | type-o rewrite + derived note (B1-03) |

## 1. K-1 — type-o note labels are unreliable (CONFIRMED)

Six rows carry type `o` (column 5), have **only a closing balance** (column 23
`CLOSING` = column 25 `مانده صورت مالی`), and **no OPENING/Debit/Credit turnover**.
They therefore violate control C-01 (movement articulation) and are exactly the
six R5 C-01 rejected rows. Their note labels (column 0) do not match their account nature.

| Excel row | Note label (col0) | Account (col10) | kol | Closing rial (col23=col25) | True nature |
|---|---|---|---|---|---|
| 121669 | `13` (prepayments) | ذخیره مالیات بر درآمد شرکت (388519) | 38 | **−4,697,329,586,452** | income-tax provision |
| 121670 | `--` / شرح کل `NO` | سودوزیان سنواتی (568491) | 56 | **+4,697,329,586,452** | retained earnings (counterpart) |
| 121671 | `6` (COGS+SG&A) | مزایای کارمندان (811225) | 81 | **+20,909,528,168,795** | early-retirement benefit expense |
| 121672 | `20` (benefits provision) | ذخیره تعهدات کارمندان بازنشسته (368199) | 36 | **−20,909,528,168,795** | benefits obligation (counterpart) |
| 157241 | `19-1` (payables) | مالیات متفرقه (328512) | 32 | **−10,000,000,000,000** | misc tax payable |
| 207127 | `9` (non-operating) | سودوزیان سال جاری (578490) | 57 | **+10,000,000,000,000** | current-year P&L (counterpart) |

Each pair nets to zero in rial. The label on the expense/provision side is wrong
or generic; the **account code + name** is the reliable signal.

**Decision rule (booklet §8 rule 8):** type-o rows are NOT auto-approved. Default
mapping is by account code + name, recorded with audit, pending A1 sign-off.
- Row 121669 (kol 38, income-tax provision) → tax note 20 (BS provision) / 20-3 (IS charge), **not** note 13.
- Rows 121671/121672 → benefits note 19 (printed) / internal 20.
- Rows 157241/207127 → misc-tax; the ±10,000,000,000,000 pair is a VAT/tax reclass between payables (19-1) and non-operating (9).

> **A1 تأیید کند:** row 121669's counterpart is retained earnings (121670), i.e. a
> *prior-period* tax adjustment, not a current-year charge. The IS 20-3 amount is
> nonetheless 4,697,329 M (see §4). The exact accounting classification (current
> charge vs prior-period adjustment) needs owner/auditor confirmation; the engine
> must surface it as an adjustment with provenance, never silently post it.

## 2. K-2 — rounding is a row-level policy, at the NOTE DISPLAY LINE (CONFIRMED, refined)

The official rounds **each note display line** half-up to million rial, then sums.
The engine currently sums rial then rounds once. Evidence (1404):

**COGS (kol 71, 41 ledger rows):**
- sum-then-round = 245,897,446 (Δ+2 vs official)
- round-each-ledger-row-then-sum = **245,897,444 = official EXACT**

**SG&A (kol 81, 37,486 ledger rows):**
- sum-then-round = 62,814,142 (Δ−1)
- round-each-ledger-row-then-sum = 62,814,740 (Δ+597 — **wrong**: micro-rows each round to 0/1)
- round-each-AccountId-then-sum = 62,814,140 (Δ−3, 97 accounts)
- **round-each-NATURE-LINE-then-sum = 62,814,143 = official EXACT**

The official note 7 table (sheet `13`, column 13 "هزینه‌های فروش، اداری و عمومی")
has 11 nature lines whose rounded values sum exactly to 62,814,143:

```
حقوق و دستمزد و مزایا            5,968,033
تعهدات آتی کارکنان              44,228,423
پاداش سنوات و رفاهی             1,944,705
خدمات دریافتی                  7,556,402
بیمه تأسیسات                        7,758
حمل و نقل                       1,031,351
اجاره، آب، برق، مخابرات           202,913
استهلاک                           395,317
کالای مصرفی                     1,352,889
آموزش                              62,331
سایر                              64,021
-----------------------------------------
جمع                            62,814,143  ✓
```

**Conclusion:** the rounding unit is the **note display line**, defined by the
NoteSpec (pack), NOT the raw ledger row and NOT the account. B1-02 must implement
half-up rounding at display-line granularity; the line grouping (account→nature)
is pack data (B1-01). For COGS the 41 rows already approximate the display lines;
for SG&A the 11 nature lines are mandatory.

> **A1 تأیید کند:** the account→nature-line map for notes 6/7 (codes 2111/2117/
> 2118/2120/2116/2113/2128/2112/2114/2119 in sheet 13 col0) is not present in the
> ledger note columns (`یادداشت جزء` for label 6 is the single string
> "بهای تمام شده و هزینه های اداری و عمومی"; `طبقه بندی` is blank). It must be
> authored as pack data from the account hierarchy. The kol71→6 / kol81→7 split
> is empirically exact (residual is pure rounding), so it is the proposed rule.

## 3. K-3 — the 8/9 difference is a statement-level reclassification (CONFIRMED)

Official IS sheet `سودوزيان`, **column 11** is the adjustment ("تعدیل") column:
- R14 note 8 (سایر درآمدها): col11 = **+1,111,554**
- R16 note 9 (غیرعملیاتی): col11 = **−1,111,554**

So 8 = 431,960 + 1,111,554 = 1,543,514 and 9 = −9,489,628 − 1,111,554 = −10,601,182.
This is a presentation reclassification between two IS lines, **not** a mapping
change. B1-03 must provide a statement-level adjustment layer (reclass entries
with provenance + audit), applied after aggregation, before display.

## 4. Tax 20-3 is a DERIVED note, not a raw-rial rounding (CONFIRMED)

Official IS note 20-3 = −4,697,329 M. The raw type-o row 121669 = −4,697,329,586,452
rial, which half-up rounds to **4,697,330** (Δ+1). The official value comes from the
**rounded tax roll-forward** (sheet `28`, note 20-1, column 10):

```
مانده ابتدای سال (opening)        4,285,509
ذخیره عملکرد سال جاری (current)          0
ذخیره عملکرد سال‌های قبل (prior)  4,697,329   ← IS 20-3
پرداخت (paid)                     −149,426
مانده پایان سال (closing)         8,833,412
```

Check: 4,285,509 + 0 + 4,697,329 − 149,426 = 8,833,412 ✓ (= BS tax payable).
Equivalently 20-3 = closing − opening + paid = 8,833,412 − 4,285,509 + 149,426 = **4,697,329**.

**Conclusion:** note 20-3 is a K5/derived note computed from the **rounded** tax
provision balances (BS) and tax paid (CF), not from half-up of the raw movement.
B1-03/B1-08 must derive it from the rounded roll-forward. The type-o rewrite
(K-1) routes row 121669 into the tax provision; the IS charge is then derived.

## 5. Internal → printed note numbering (K-4, CONFIRMED)

From BS sheet `وضعيت مالي` (col2 internal, col3 printed) and IS sheet `سودوزيان`:

| Internal | Printed | Meaning |
|---|---|---|
| 5,6,7,8,9,10,11,13,14,15 | same | IS + most BS assets |
| 12-1, 12-2 | 12 | receivables (current / non-current) |
| 16, 17-1, 17-2 | 16 | capital + capital-in-transit |
| 18 | 17 | legal reserve |
| 19-1, 19-2 | 18 | payables (current / non-current) |
| 20 | 19 | benefits provision |
| 21 | 20 | tax payable |
| 22 | 21 | advances received |
| 20-3 | 20 (tax) | IS tax charge |

This map is **pack data** (StatementTemplate), never source code (booklet §0.5, K-4).

## 6. What is NOT a source defect (corrections to prior agent verdicts)

- "20-3 absent from source" — **FALSE** (K-1): present at row 121669, mislabeled.
- "6/7 difference is a source problem" — **FALSE** (K-2): row-level rounding policy.
- "8/9 needs a mapping change" — **FALSE** (K-3): statement-level reclass column.

The remaining genuine source/owner items (not engine bugs) are catalogued in
`DATA_REQUIREMENTS_MATRIX.md` and `docs/discrepancies.json` (e.g. note 12 `#REF!`,
VAT roll-forward, gas volumes, tax-assessment table).
