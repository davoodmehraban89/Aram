# A1-02 — Ledger Dictionary (`source_1403.xlsx` / `source_1404.xlsx`, sheet `Source`)

> Role: A1. Read-only. Header is Excel row 2; data starts row 3. Columns located by
> header name, never fixed index (layouts differ between vintages).

## 1. Columns (26)

| Idx | Header | Meaning | Notes |
|---|---|---|---|
| 0 | `یادداشت کل` | internal note label | unreliable for type-o rows (K-1); 20 numeric labels only |
| 1 | `شرح کل` | note title | e.g. "بهای تمام شده درآمد های عملیاتی"; `NO` for some retained-earnings rows |
| 2 | `یادداشت جزء` | sub-note | label 6 = single string "بهای تمام شده و هزینه های اداری و عمومی" |
| 3 | `جاری / سرمایه ای` | current / capital flag | mostly blank |
| 4 | `حساب` | account code (pilot) | used with kol for hierarchy |
| 5 | `نوع` | row type | see §2 |
| 6 | `year` | fiscal year | 1402/1403/1404 |
| 7 | `kol` | general-ledger (کل) code | 11 cash, 14 group-current, 16 receivables-employees, 22 WIP, 32 gov-payables, 36 provisions, 38 tax-provision, 56 prior-year P&L, 57 current P&L, 61 sales, 69 non-op income, 71 COGS, 81 current expenses |
| 8 | `KOL_NAME` | kol name | |
| 9 | `AccountId` | account id | |
| 10 | `ACCOUNT_NAME` | account name | reliable nature signal for type-o rows |
| 11–18 | `T1_CODE/NAME … T4_CODE/NAME` | 4-level counterparty/segment hierarchy | T1=region/center, T2=counterparty, T3/T4=detail; source of related-party + province detail |
| 19 | `OPENING` | opening balance rial | None on type-o adjustment rows |
| 20 | `Debit` | debit turnover rial | |
| 21 | `Credit` | credit turnover rial | |
| 22 | `PERIODTURNOVER` | net period turnover rial | |
| 23 | `CLOSING` | closing balance rial | wrong-signed for 12-1/13/19-1 if used alone |
| 24 | `طبقه بندی` | classification | **blank** in 1404 (cannot drive 6/7 split) |
| 25 | `مانده صورت مالی` | statement balance rial | **authoritative** for note totals; equals CLOSING on type-o rows |

## 2. Row types (`نوع`, column 5) — 1404 census

| Type | Count | Interpretation (proposed) |
|---|---|---|
| `o` | 131,236 | ordinary ledger row (opening + turnover + closing) |
| `E` | 13 | employee receivable adjustment (مساعده تقسیطی) |
| `OE` | 13 | opening-equity variant of E |
| `e` | 9 | group-company long-term balance adjustment |
| `Oe` | 6 | opening variant of e |
| `oe` | 4 | COGS adjustment (بهای تمام شده خدمات) |
| `E2` | 1 | group inter-company current account |

> **A1 تأیید کند:** the precise semantics of `E/OE/e/Oe/oe/E2` (46 rows total) need
> owner/auditor confirmation. They are adjustment rows concentrated in employee
> receivables (kol 16), group companies (kol 14) and COGS (kol 71). The dominant
> `o` type is the ordinary row. **Type-o adjustment rows with closing-only balances
> (the six K-1 pairs) violate C-01** and must not be auto-approved.

## 3. Note-label census (1404, measured)

Numeric labels (20): `5`(5 rows), `6`(37,539), `8`(14), `9`(30), `10`(14,899),
`11`(65), `12-1`(28,977), `12-2`(7,815), `13`(3,657), `14`(385), `15`(407),
`16`(1), `17-1`(1), `17-2`(1), `18`(1), `19-1`(25,121), `19-2`(7), `20`(47),
`21`(1), `22`(174).
Non-numeric: `0`(8,192), `-`(3,910), `--`(13), `#N/A`(20).

> The booklet K-5 quotes larger non-numeric counts (≈7,431 `-`, ≈15,671 `0/NO`,
> ≈71 `--`, ≈87 `#N/A`); those appear to be cross-year totals. The **1404-only**
> measured counts above are authoritative for this file. Notes **1–4, 7, 23–29**
> and "سایر اطلاعات مالی" have **no ledger label** — they are derived, manual, or
> budget inputs (see DATA_REQUIREMENTS_MATRIX.md).

## 4. Year populations and the 1403 vintage difference

| File | year=1402 | year=1403 | year=1404 |
|---|---|---|---|
| source_1403.xlsx | 82,627 | 121,548 | — |
| source_1404.xlsx | — | 121,616 | 131,282 |

The 1403 population differs by **68 rows** between the two files (121,548 vs
121,616) — evidence of restatement/adjustment rows added in the 1404 vintage.
**Both files' 1403 rows are as-reported** (assets ≈ 369,190,079 M), NOT the
restated 543,973,917 M shown in the official 1404 comparative column. The
restatement (+174,783,840 M assets) exists only in the official workbook, not in
any ledger → RestatementSet needs explicit owner input (booklet §4-4 note 22).

## 5. Sign convention differs by year within source_1404

- year=1404 rows: `مانده صورت مالی` is statement-signed (assets +, liabilities +, income +).
- year=1403 rows: `مانده صورت مالی` is raw trial-balance signed (assets +, liabilities/equity −, income −). Applying the section sign reproduces as-reported 1403 (12/15 exact, 3 rounding ±1).

The engine must normalize signs per year/vintage before aggregation (B1-02 display-sign policy).
