# A1-03 — Note Catalog Verification (financial_1402/1403/1404.xlsx)

> Role: A1. Read-only verification of booklet 3 §4 against the three official
> workbooks. Sheet tabs are **print pages**, not note numbers.

## 1. Workbook structure (1404, measured)

`financial_1404.xlsx` has **37 sheet tabs** (booklet §4 says "39 print sheets";
the difference is that tabs `36-37` are combined into one):

```
سودوزيان (IS) | وضعيت مالي (BS) | حقوق مالكانه (EQ) | جريان هاي نقدي (CF)
6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35
36-37 38 39   ← سایر اطلاعات مالی (budget)
```

`financial_1402.xlsx` and `financial_1403.xlsx` have the same layout family and
serve as prior-year golden tests. **1402 uses different internal note numbers**
(12 vs 12-1/12-2, 19 vs 19-1/19-2, 17 vs 16) — the pack must carry a per-year map.

## 2. Sheet → printed-note map (1404, verified)

| Sheet | Printed note(s) | Table type |
|---|---|---|
| 6 | 1 (کلیات) | K4 |
| 7, 8, 9 | 2, 3, 4 (standards/policies/judgements) | K4 |
| 10, 11 | 5 (revenue + m³) | K1+K3 |
| 12 | 6 (COGS) | K1 |
| 13 | 7 (SG&A) **and 8 (other income) and 9 (non-op)** | K1 |
| 14 | 10 (PPE roll-forward) | K2 |
| 15 | 10-1/2/3 (PPE sub-notes) | K4/K8 |
| 16 | 10-10 (insurance/projects) | K1/K8 |
| 17 | 10-11/12 (contractors/ownership) | K3 |
| 18 | 10-13 (capital items in warehouse) | K1 |
| 19 | 11 (intangibles) | K2 |
| 20, 21 | 12 (receivables) | K3 |
| 22 | **13 (prepayments) AND 14 (inventories)** | K1+K2 |
| 23 | 15 (cash) + 16/17 refs | K1 |
| 24, 25, 26, 27 | 18 (payables; 27 = 18-2 long-term) | K3 |
| 28 | 20 (tax: 20-1 roll-forward, 20-2 multi-year, 20-3 charge) | K2+K9 |
| 29 | 21 (advances received + dividends payable) | K1+K2 |
| 30 | **23 (ops cash) AND 24 (non-cash)** | K5 |
| 31 | 25-4 (credit risk) | K6 |
| 32 | 25-5 (liquidity risk) | K6 |
| 33, 34 | 27 (related parties) | K3+K4 |
| 35 | 28 (contingencies) | K4+K1 |
| 36-37, 38, 39 | سایر اطلاعات مالی (budget vs actual, justification, sources/uses) | K7 |

> **Never key verification on sheet name.** Sheet `13` holds notes 7/8/9; sheet
> `22` holds notes 13/14; sheet `30` holds notes 23/24. The golden extractor must
> emit the **printed note number + table id**, not the sheet name.

## 3. Four statements (verified row/column structure, 1404)

- **BS** (`وضعيت مالي`): 24 rows; 3 comparative columns — 1404/12/29 (col5),
  1403/12/30 restated (col7), 1403/01/01 restated. Internal note col2, printed col3.
  Control: assets = liabilities + equity = 733,743,718 M.
- **IS** (`سودوزيان`): 11 rows; col5=1404, col7=1403 restated, **col11=تعدیل (reclass)**.
  Net loss 1404 = −79,368,898; 1403 restated = −28,361,429.
- **EQ** (`حقوق مالكانه`): 4 components × ~15 movement rows; restated opening carried
  in the 1404 file (−38,949,540 − 37,205,593 = −76,155,133 → … → −183,885,460 = BS).
- **CF** (`جريان هاي نقدي`): 22 rows; ops 99,230,533 − tax 149,426; investing
  −82,458,602 − 52,212; financing 0; Δ16,570,293 + FX 12,556; 3,368,287 → 19,951,136 = BS cash.

## 4. Source defects the golden extractor must record as REF_ERROR (not zero)

- Sheet `10` (revenue m³): `#REF!`.
- Sheet `13` R30 (note 8 header): `#REF!`.
- Sheet `20`/`21` (note 12 long-term receivables roll-forward): `#REF!` + rial
  contamination −36,500,000,000,000; BS non-current receivable 8,310,168 absent from sheet.
- Sheet `28` R5 (note 20-1 header): `#REF!`.
- Sheet `39` (budget): `#REF!`.
- Note 1 history (sheet 6): wrong company name "شرکت داده پردازان نفت".
- CF note reference `46268` = FX gain 12,556 misparsed as a note number.

Per booklet §8 rule 13, `#REF!` cells are **MISSING_OFFICIAL / REF_ERROR**, never 0.

## 5. Items flagged «A1 تأیید کند»

- Exact printed number of the **dividends-payable** table on sheet 29 (booklet §4-4 note 21).
- The 6/7 nature-line split rule (see IS_RESIDUE.md §2) — pack data, not ledger columns.
- Per-year internal→printed map for 1402/1403 (1402 differs; verify cell ranges in golden extract).
