# WO-A Task C — 1404 reconciliation with 1403 comparatives

Draft evidence from base `6bad2e5f29717403c4e956b597f28b89e11eb27b` and work-order checkpoint `1169fc052a7838f27afd06ddf9e5a93bce989aa1`.

## Method and coverage

- Each period was imported into a fresh migrated SQLite database from its own ledger. Only the rows for the stated fiscal year were imported; the comparative copy in the 1404 ledger was not imported a second time.
- Ran `parse_ledger`, `import_ledger_balances`, `aggregate_by_account`, `build_statements` and `compare_built_statements`. Both BS and IS were persisted in Draft for each period. The comparative column below compares the independent 1403 build with the **restated** 1403 column of the 1404 official workbook. The third, opening BS column is outside the two-period order.
- Source for assignments was `data/mappings/mapping_1404_clean.csv`: match account code, entry type and supplied T1/T4/capital discriminators. Capital class came from the source ledger at the same physical row via the Task A XML cache. For a canonical account, all balance-bearing rows must agree on one `Mapped` note before inserting a `MappingRule`. Ambiguous, unmapped, equity-only and other excluded amounts remained outside the candidate. Section, sign and configured rounding came from the existing section map and IS presentation rules. No adjustment, restatement fixture or embedded ledger note was used to set a candidate amount.
- The workbook was read with `read_only=True, data_only=True`. Each numeric financial or control cell in columns F/H is enumerated below, including printed totals and absent engine outputs. The comparison service result was cross-checked against the saved statement line and direct source cell. Amounts in tables are **million rial**, and difference is candidate minus official.

| Period | Imported raw rows | Other-year rows omitted | Parser skips (all years scanned) | Aggregated account keys | Exact closing sum (rial) | Build basis | Mapped account keys |
|---|---:|---:|---:|---:|---:|---|---:|
| 1404 | 131,280 | 121,614 | 4 | 229 | 0 | `statement_balance` | 184 |
| 1403 | 121,546 | 82,627 | 3 | 380 | 0 | `statement_balance` | 287 |

- 1404 source parser skips: row 23 (row 23: ACCOUNT_NAME is required); row 24 (row 24: ACCOUNT_NAME is required); row 121655 (row 121655: ACCOUNT_NAME is required); row 121656 (row 121656: ACCOUNT_NAME is required)

- 1403 source parser skips: row 82650 (row 82650: ACCOUNT_NAME is required); row 82651 (row 82651: ACCOUNT_NAME is required); row 204178 (row 204178: حساب is required)

## Unexplained differences

The signed and absolute sums use comparable detail lines once. Printed totals and unlabeled controls are not added a second time. Possible cause labels do not clear a difference. Missing candidate values are unknown, so a full unexplained total for a statement with missing detail is indeterminate. The partial sums below remain quantifiable.

| Statement | Period | Numeric rows | Comparable | Matches | Missing detail | Missing totals/controls | Signed partial | Absolute partial | Full unexplained total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| BS | 1404 | 26 | 11 | 6 | 6 | 9 | -144,366,643 | 144,367,315 | indeterminate |
| BS | 1403 | 26 | 11 | 5 | 6 | 9 | -265,324,039 | 265,354,713 | indeterminate |
| IS | 1404 | 10 | 4 | 1 | 2 | 4 | -56,245,780 | 58,524,974 | indeterminate |
| IS | 1403 | 10 | 4 | 0 | 2 | 4 | -960,069 | 3,459,329 | indeterminate |

## Row-by-row comparison

Official sheet names are `وضعيت مالي` (BS) and `سودوزيان` (IS).

### BS — 1404

Persisted statement ID 1, version 1 (period-local database).

| Cell | Official line | Note | Candidate | Official | Difference | Engine line ID | Probable cause or status |
|---|---|---|---:|---:|---:|---:|---|
| F10 | دارایی‌هاي ثابت مشهود | 10 | 660,938,722 | 673,740,637 | -12,801,915 | 1 | engine gap: candidate account withheld |
| F11 | دارایی‌هاي نامشهود | 11 | 242,194 | 242,194 | 0 | 2 | match |
| F12 | دریافتنی‌های تجاری و سایر دریافتنی‌ها | 12-2 | — | 8,310,168 | — | — | engine gap: candidate account withheld |
| F13 | جمع دارایی‌هاي غير جاري | — | — | 682,292,999 | — | — | engine gap: printed subtotal/total not emitted |
| F15 | پيش‌پرداخت‌ها | 13 | 556,200 | 6,839,535 | -6,283,335 | 4 | engine gap: candidate account withheld |
| F16 | موجودي مواد و كالا | 14 | 11,273,986 | 11,273,650 | 336 | 5 | engine gap: candidate account withheld |
| F17 | دریافتنی‌هاي تجاری و ساير دريافتني‌ها | 12-1 | 8,056,427 | 13,386,398 | -5,329,971 | 3 | engine gap: candidate account withheld |
| F18 | موجودی نقد | 15 | 19,951,136 | 19,951,136 | 0 | 6 | match |
| F19 | جمع دارایی‌هاي  جاري | — | — | 51,450,719 | — | — | engine gap: printed subtotal/total not emitted |
| F20 | جمع دارایی‌ها | — | — | 733,743,718 | — | — | engine gap: printed subtotal/total not emitted |
| F23 | سرمايه | 16 | 20,000,000 | 20,000,000 | 0 | 10 | match |
| F24 | کاهش سرمایه در جریان | 17-1 | — | 0 | — | — | missing mapping / engine gap: no eligible persisted line |
| F25 | افزایش سرمایه در جریان | 17-2 | — | 0 | — | — | missing mapping / engine gap: no eligible persisted line |
| F26 | اندوخته قانوني | 18 | 1,614 | 1,614 | 0 | 11 | match |
| F27 | زیان انباشته | — | — | -203,887,074 | — | — | engine gap: line has no note key |
| F28 | جمع حقوق مالکانه | — | — | -183,885,460 | — | — | engine gap: printed subtotal/total not emitted |
| F31 | پرداختنی‌های تجاری و سایر پرداختنی‌ها | 19-2 | — | 630,414,220 | — | — | engine gap: candidate account withheld |
| F32 | ذخیره مزایای پایان خدمت و تعهدات آتی کارکنان | 20 | 133,078,121 | 133,078,121 | 0 | 8 | match |
| F33 | جمع بدهی‌های غیرجاری | — | — | 763,492,341 | — | — | engine gap: printed subtotal/total not emitted |
| F35 | پرداختنی‌های تجاری و سایر پرداختنی‌ها | 19-1 | 25,290,218 | 145,241,976 | -119,951,758 | 7 | engine gap: candidate account withheld |
| F36 | مالیات پرداختنی | 21 | — | 8,833,412 | — | — | engine gap: candidate account withheld |
| F37 | پیش‌دریافت‌ها | 22 | 61,449 | 61,449 | 0 | 9 | match |
| F38 | جمع بدهی‌های جاری | — | — | 154,136,837 | — | — | engine gap: printed subtotal/total not emitted |
| F39 | جمع بدهی‌ها | — | — | 917,629,178 | — | — | engine gap: printed subtotal/total not emitted |
| F40 | جمع حقوق مالکانه و بدهی‌ها | — | — | 733,743,718 | — | — | engine gap: printed subtotal/total not emitted |
| F44 | Unlabeled workbook control | — | — | 0 | — | — | engine gap: unlabeled control cell |

### BS — 1403

Persisted statement ID 1, version 1 (period-local database).

| Cell | Official line | Note | Candidate | Official | Difference | Engine line ID | Probable cause or status |
|---|---|---|---:|---:|---:|---:|---|
| H10 | دارایی‌هاي ثابت مشهود | 10 | 320,998,374 | 502,938,206 | -181,939,832 | 1 | engine gap: candidate account withheld |
| H11 | دارایی‌هاي نامشهود | 11 | 192,282 | 216,237 | -23,955 | 2 | unexplained; inspect mapping, source and presentation basis |
| H12 | دریافتنی‌های تجاری و سایر دریافتنی‌ها | 12-2 | — | 10,811,230 | — | — | engine gap: candidate account withheld |
| H13 | جمع دارایی‌هاي غير جاري | — | — | 513,965,673 | — | — | engine gap: printed subtotal/total not emitted |
| H15 | پيش‌پرداخت‌ها | 13 | -1,088,917 | 3,354,446 | -4,443,363 | 4 | engine gap: candidate account withheld |
| H16 | موجودي مواد و كالا | 14 | 8,320,380 | 8,305,043 | 15,337 | 5 | engine gap: candidate account withheld |
| H17 | دریافتنی‌هاي تجاری و ساير دريافتني‌ها | 12-1 | 9,708,148 | 14,980,468 | -5,272,320 | 3 | engine gap: candidate account withheld |
| H18 | موجودی نقد | 15 | 3,368,287 | 3,368,287 | 0 | 6 | match |
| H19 | جمع دارایی‌هاي  جاري | — | — | 30,008,244 | — | — | engine gap: printed subtotal/total not emitted |
| H20 | جمع دارایی‌ها | — | — | 543,973,917 | — | — | engine gap: printed subtotal/total not emitted |
| H23 | سرمايه | 16 | 20,000,000 | 20,000,000 | 0 | 10 | match |
| H24 | کاهش سرمایه در جریان | 17-1 | — | 0 | — | — | missing mapping / engine gap: no eligible persisted line |
| H25 | افزایش سرمایه در جریان | 17-2 | — | 0 | — | — | missing mapping / engine gap: no eligible persisted line |
| H26 | اندوخته قانوني | 18 | 1,614 | 1,614 | 0 | 11 | match |
| H27 | زیان انباشته | — | — | -124,518,176 | — | — | engine gap: line has no note key |
| H28 | جمع حقوق مالکانه | — | — | -104,516,562 | — | — | engine gap: printed subtotal/total not emitted |
| H31 | پرداختنی‌های تجاری و سایر پرداختنی‌ها | 19-2 | — | 466,724,525 | — | — | engine gap: candidate account withheld |
| H32 | ذخیره مزایای پایان خدمت و تعهدات آتی کارکنان | 20 | 94,199,107 | 94,199,107 | 0 | 8 | match |
| H33 | جمع بدهی‌های غیرجاری | — | — | 560,923,632 | — | — | engine gap: printed subtotal/total not emitted |
| H35 | پرداختنی‌های تجاری و سایر پرداختنی‌ها | 19-1 | 9,555,467 | 83,215,373 | -73,659,906 | 7 | engine gap: candidate account withheld |
| H36 | مالیات پرداختنی | 21 | — | 4,285,509 | — | — | engine gap: candidate account withheld |
| H37 | پیش‌دریافت‌ها | 22 | 65,965 | 65,965 | 0 | 9 | match |
| H38 | جمع بدهی‌های جاری | — | — | 87,566,847 | — | — | engine gap: printed subtotal/total not emitted |
| H39 | جمع بدهی‌ها | — | — | 648,490,479 | — | — | engine gap: printed subtotal/total not emitted |
| H40 | جمع حقوق مالکانه و بدهی‌ها | — | — | 543,973,917 | — | — | engine gap: printed subtotal/total not emitted |
| H44 | Unlabeled workbook control | — | — | 0 | — | — | engine gap: unlabeled control cell |

### IS — 1404

Persisted statement ID 2, version 1 (period-local database).

| Cell | Official line | Note | Candidate | Official | Difference | Engine line ID | Probable cause or status |
|---|---|---|---:|---:|---:|---:|---|
| F10 | درآمدهاي عملياتي | 5 | 243,097,686 | 243,097,686 | 0 | 12 | match |
| F11 | بهاي تمام شده درآمدهاي عملياتي | 6 | -302,171,267 | -245,897,444 | -56,273,823 | 13 | engine gap: candidate account withheld |
| F12 | زیان ناخالص | — | — | -2,799,758 | — | — | engine gap: printed subtotal/total not emitted |
| F13 | هزينه‌هاي فروش، اداري و عمومي | 7 | — | -62,814,143 | — | — | missing mapping / engine gap: no eligible persisted line |
| F14 | ساير درآمدها | 8 | 431,960 | 1,543,514 | -1,111,554 | 14 | unexplained; inspect mapping, source and presentation basis |
| F15 | زیان عملياتي | — | — | -64,070,387 | — | — | engine gap: printed subtotal/total not emitted |
| F16 | ساير درآمدها و هزینه‌هاي غيرعملياتي | 9 | -9,461,585 | -10,601,182 | 1,139,597 | 15 | engine gap: candidate account withheld |
| F17 | زیان قبل از مالیات | — | — | -74,671,569 | — | — | engine gap: printed subtotal/total not emitted |
| F18 | هزينه ماليات بر درآمد | 20-3 | — | -4,697,329 | — | — | missing mapping / engine gap: no eligible persisted line |
| F19 | زیان خالص | — | — | -79,368,898 | — | — | engine gap: printed subtotal/total not emitted |

### IS — 1403

Persisted statement ID 2, version 1 (period-local database).

| Cell | Official line | Note | Candidate | Official | Difference | Engine line ID | Probable cause or status |
|---|---|---|---:|---:|---:|---:|---|
| H10 | درآمدهاي عملياتي | 5 | 174,585,509 | 174,585,508 | 1 | 12 | possible unit or rounding |
| H11 | بهاي تمام شده درآمدهاي عملياتي | 6 | -178,274,632 | -176,383,618 | -1,891,014 | 13 | engine gap: candidate account withheld |
| H12 | زیان ناخالص | — | — | -1,798,110 | — | — | engine gap: printed subtotal/total not emitted |
| H13 | هزينه‌هاي فروش، اداري و عمومي | 7 | — | -25,354,498 | — | — | missing mapping / engine gap: no eligible persisted line |
| H14 | ساير درآمدها | 8 | 766,909 | 1,085,594 | -318,685 | 14 | unexplained; inspect mapping, source and presentation basis |
| H15 | زیان عملياتي | — | — | -26,067,014 | — | — | engine gap: printed subtotal/total not emitted |
| H16 | ساير درآمدها و هزینه‌هاي غيرعملياتي | 9 | 1,877,429 | 627,800 | 1,249,629 | 15 | engine gap: candidate account withheld |
| H17 | زیان قبل از مالیات | — | — | -25,439,214 | — | — | engine gap: printed subtotal/total not emitted |
| H18 | هزينه ماليات بر درآمد | 20-3 | — | -2,922,215 | — | — | missing mapping / engine gap: no eligible persisted line |
| H19 | زیان خالص | — | — | -28,361,429 | — | — | engine gap: printed subtotal/total not emitted |

## Mapping exclusions and next changes

| Period | Disposition | Canonical accounts | Balance-bearing rows | Exact signed effective amount (rial) |
|---|---|---:|---:|---:|
| 1404 | EquityOnly | 1 | 12 | 129,215,504,848,381 |
| 1404 | NoNote_PairedZeroNet | 4 | 6,738 | 0 |
| 1404 | engine gap: canonical account has multiple dispositions | 14 | 13,087 | -719,905,376,780,127 |
| 1404 | missing mapping | 1 | 2 | 0 |
| 1403 | EquityOnly | 1 | 58 | 61,873,367,299,875 |
| 1403 | NoNote_PairedZeroNet | 4 | 6,354 | 0 |
| 1403 | engine gap: canonical account has multiple dispositions | 13 | 12,695 | -280,594,008,967,326 |

Smallest product follow-ups:

1. Carry the matched row discriminators into the statement rule lookup so a canonical account can contribute to different notes only where the cleaned rules determine each row unambiguously.
2. Provide explicit versioned presentation rows for printed totals, accumulated loss and other lines lacking a compatible note-backed output. Compare the restated prior column using documented adjustments only after confirming provenance and the source basis.
3. Obtain authorized source evidence for the six row-level closing exceptions already recorded in `docs/mapping_cleanup_report.md`; this run made no corrections to them.

## Protected-file SHA-256

All 13 files under `data/` and `samples/` were hashed before and after the run. The manifests were byte-identical.

```text
eca2ddd234433245ca681e32f55d92003f899ca329e7235d2d5df3966163f3e2  data/auditor_reports/auditor_1402.pdf
1c67ca03fa3addb834e7764f6de0c7e7d7853c47603f08670932148e16645d69  data/auditor_reports/auditor_1403.pdf
b6ad99d5efacc403c4837a52326f32af62ee02dc9621ce7443389139bcc617cf  data/auditor_reports/auditor_1404.pdf
8b3f94389e61b76775e00b8bec8b9e241f7cce5097505c61199574855adae574  data/mappings/mapping_1404.xlsx
84571b9ad3ef441860cefec706ecd76b457654913f252097a678262ff4a231c0  data/mappings/mapping_1404_clean.csv
df40940eba3d286f82df364bc84e14cd6796ab3e1f8c4fff658408182282f4ef  data/official_statements/financial_1402.xlsx
aeb279a3a01058b6998b998a2a44cf68b48a1081f477b87e271ceb2984d23abe  data/official_statements/financial_1403.xlsx
f764e3b6a2b6135997248bfad0b5a60edc9be9ed3dfef8631096c50713552bd3  data/official_statements/financial_1404.xlsx
747fae7b8de9866dfbb45ce3a983584a8ac832def59f2c65874302f0f87cbb22  data/source_ledgers/source_1403.xlsx
5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044  data/source_ledgers/source_1404.xlsx
3c609e574883b252248d839bd1340ec9232a49d008a58c48a4d13143d19129aa  data/templates/audit_organization_sample.pdf
e14a7feb80a216d79ed9cb6dde2b0df3e55317f3da6b26efc77f7118f4702b6f  samples/Aram_Pilot_Input_and_Mapping_Template_v0.1.xlsx
2e5903d0f726d5bf56647d88dc3ca26f1816d5ea3e348fa26ad682fa4f636ee4  samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx
```

## Verification

- An independent read of the XLSX XML closing cells matched the persisted closing amount and physical source row for all 121,546 imported 1403 rows and all 131,280 imported 1404 rows. The two parser skips within each target year had blank opening, debit, credit and closing cells.
- Ran `PYTHONPATH=src pytest -o addopts='' -q tests/test_statement_compare_r3.py tests/test_multi_period.py tests/test_pilot_v02_import.py` from `backend/`: 24 passed, 4 skipped, 1 dependency deprecation warning.
- The persisted candidate used separate period-local databases. This measures the ledger-derived values against the official comparative column. It does not certify the app's cross-year snapshot binding or the restatement itself.

Financial acceptance remains open. Technical integration requires independent review and the checks for the final PR SHA.
