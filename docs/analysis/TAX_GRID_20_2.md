# Tax grid 20-2 — read-only cell witness

Reproduce: `python tools/audit_tax_grid.py > docs/analysis/TAX_GRID_20_2.md`

- `data/official_statements/financial_1404.xlsx` SHA-256: `f764e3b6a2b6135997248bfad0b5a60edc9be9ed3dfef8631096c50713552bd3`
- `data/source_ledgers/source_1404.xlsx` SHA-256: `5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044`

Scope: **209** golden numeric cells on sheet 28, rows 17–44. This is not the entire sheet. Year headers, hidden rows and auxiliary columns remain explicit; none is silently dropped.

## Source account query

Predicate: `year in (1403,1404) AND AccountId = 388519`, across **all** notes. Amounts below are raw rials; blank numeric fields contribute zero, which does not imply that a movement was recorded.

Source headers: `یادداشت کل | شرح کل | یادداشت جزء | جاری / سرمایه ای | حساب | نوع | year | kol | KOL_NAME | AccountId | ACCOUNT_NAME | T1_CODE | T1_NAME | T2_CODE | T2_NAME | T3_CODE | T3_NAME | T4_CODE | T4_NAME | OPENING | Debit | Credit | PERIODTURNOVER | CLOSING | طبقه بندی | مانده صورت مالی`

| year | note | AccountId | detail | rows | OPENING | Debit | Credit | PERIODTURNOVER | CLOSING | statement balance |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1403 | 13 | 388519 | پیش‌پرداخت مالیات بر ارزش افزوده | 19 | 6219551773122 | 8437126 | 8894548415614 | -8894539978488 | -2674988205366 | 1610520767205 |
| 1403 | 21 | 388519 | ماليات پرداختني | 1 | 0 | 0 | 0 | 0 | 0 | -4285508972571 |
| 1404 | 13 | 388519 | پیش‌پرداخت مالیات بر ارزش افزوده | 3 | -2674988205366 | 1159491751997 | 1010073796736 | 149417955261 | -7222899836557 | 1610512330079 |
| 1404 | 21 | 388519 | ماليات پرداختني | 1 | 0 | 0 | 0 | 0 | 0 | -8833412166636 |

## Cell-level inventory

Values are cached official values, **not** engine results. Column B identifies the tax assessment year, not the source ledger period. A blank B is left blank. `historical raw` flags rows 20–32, whose amounts are not safely convertible by a global rounding rule.

| cell | assessment year (B) | hidden row | field | raw value | evidence class |
|---|---|---|---|---:|---|
| I17 | سال مالی  | False | declared tax | 1404 | year label, not an amount |
| S17 | سال مالی  | False | comparative payable | 1403 | year label, not an amount |
| B20 | 1388 | True | year | 1388 | year label, not an amount |
| E20 | 1388 | True | declared profit/loss | 71967465348 | historical raw; no asserted assessment-year mapping |
| G20 | 1388 | True | declared taxable income | 71967465348 | historical raw; no asserted assessment-year mapping |
| I20 | 1388 | True | declared tax | 71967465348 | historical raw; no asserted assessment-year mapping |
| K20 | 1388 | True | assessed tax | 121229170094 | historical raw; no asserted assessment-year mapping |
| M20 | 1388 | True | final tax | 121229170094 | historical raw; no asserted assessment-year mapping |
| O20 | 1388 | True | paid | 121229170094 | historical raw; no asserted assessment-year mapping |
| Q20 | 1388 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| R20 | 1388 | True | auxiliary | 0 | auxiliary column; no asserted ledger mapping |
| S20 | 1388 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B21 | 1389 | True | year | 1389 | year label, not an amount |
| E21 | 1389 | True | declared profit/loss | 24246018480 | historical raw; no asserted assessment-year mapping |
| G21 | 1389 | True | declared taxable income | 24246018480 | historical raw; no asserted assessment-year mapping |
| I21 | 1389 | True | declared tax | 24246018480 | historical raw; no asserted assessment-year mapping |
| K21 | 1389 | True | assessed tax | 668577875000 | historical raw; no asserted assessment-year mapping |
| M21 | 1389 | True | final tax | 752447148079 | historical raw; no asserted assessment-year mapping |
| O21 | 1389 | True | paid | 752447148079 | historical raw; no asserted assessment-year mapping |
| Q21 | 1389 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S21 | 1389 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B22 | 1390 | True | year | 1390 | year label, not an amount |
| E22 | 1390 | True | declared profit/loss | -3363337220830 | historical raw; no asserted assessment-year mapping |
| G22 | 1390 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I22 | 1390 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K22 | 1390 | True | assessed tax | 6425444792 | historical raw; no asserted assessment-year mapping |
| M22 | 1390 | True | final tax | 6425444792 | historical raw; no asserted assessment-year mapping |
| O22 | 1390 | True | paid | 6425444792 | historical raw; no asserted assessment-year mapping |
| Q22 | 1390 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S22 | 1390 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B23 | 1391 | True | year | 1391 | year label, not an amount |
| E23 | 1391 | True | declared profit/loss | -1180514176574 | historical raw; no asserted assessment-year mapping |
| G23 | 1391 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I23 | 1391 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K23 | 1391 | True | assessed tax | 350453304588 | historical raw; no asserted assessment-year mapping |
| M23 | 1391 | True | final tax | 0 | historical raw; no asserted assessment-year mapping |
| O23 | 1391 | True | paid | 350453304588 | historical raw; no asserted assessment-year mapping |
| Q23 | 1391 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S23 | 1391 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B24 | 1392 | True | year | 1392 | year label, not an amount |
| E24 | 1392 | True | declared profit/loss | -1121396035769 | historical raw; no asserted assessment-year mapping |
| G24 | 1392 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I24 | 1392 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K24 | 1392 | True | assessed tax | 1002894539540 | historical raw; no asserted assessment-year mapping |
| M24 | 1392 | True | final tax | 1452398571634 | historical raw; no asserted assessment-year mapping |
| O24 | 1392 | True | paid | 1227150992000 | historical raw; no asserted assessment-year mapping |
| Q24 | 1392 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S24 | 1392 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B25 | 1393 | True | year | 1393 | year label, not an amount |
| E25 | 1393 | True | declared profit/loss | -3141250127870 | historical raw; no asserted assessment-year mapping |
| K25 | 1393 | True | assessed tax | 160769379473 | historical raw; no asserted assessment-year mapping |
| M25 | 1393 | True | final tax | 196329989854 | historical raw; no asserted assessment-year mapping |
| O25 | 1393 | True | paid | 196329989854 | historical raw; no asserted assessment-year mapping |
| Q25 | 1393 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S25 | 1393 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| E26 |  | True | declared profit/loss | -728758171414 | historical raw; no asserted assessment-year mapping |
| G26 |  | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I26 |  | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K26 |  | True | assessed tax | 71660879442 | historical raw; no asserted assessment-year mapping |
| M26 |  | True | final tax | 71660879442 | historical raw; no asserted assessment-year mapping |
| O26 |  | True | paid | 71660879442 | historical raw; no asserted assessment-year mapping |
| Q26 |  | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S26 |  | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B27 | 1388 | True | year | 1388 | year label, not an amount |
| E27 | 1388 | True | declared profit/loss | 71967465348 | historical raw; no asserted assessment-year mapping |
| G27 | 1388 | True | declared taxable income | 71967465348 | historical raw; no asserted assessment-year mapping |
| I27 | 1388 | True | declared tax | 71967465348 | historical raw; no asserted assessment-year mapping |
| K27 | 1388 | True | assessed tax | 121229170094 | historical raw; no asserted assessment-year mapping |
| M27 | 1388 | True | final tax | 121229170094 | historical raw; no asserted assessment-year mapping |
| O27 | 1388 | True | paid | 121229170094 | historical raw; no asserted assessment-year mapping |
| Q27 | 1388 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| R27 | 1388 | True | auxiliary | 0 | auxiliary column; no asserted ledger mapping |
| S27 | 1388 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B28 | 1389 | True | year | 1389 | year label, not an amount |
| E28 | 1389 | True | declared profit/loss | 24246018480 | historical raw; no asserted assessment-year mapping |
| G28 | 1389 | True | declared taxable income | 24246018480 | historical raw; no asserted assessment-year mapping |
| I28 | 1389 | True | declared tax | 24246018480 | historical raw; no asserted assessment-year mapping |
| K28 | 1389 | True | assessed tax | 668577875000 | historical raw; no asserted assessment-year mapping |
| M28 | 1389 | True | final tax | 752447148079 | historical raw; no asserted assessment-year mapping |
| O28 | 1389 | True | paid | 752447148079 | historical raw; no asserted assessment-year mapping |
| Q28 | 1389 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S28 | 1389 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B29 | 1390 | True | year | 1390 | year label, not an amount |
| E29 | 1390 | True | declared profit/loss | -3363337220830 | historical raw; no asserted assessment-year mapping |
| G29 | 1390 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I29 | 1390 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K29 | 1390 | True | assessed tax | 6425444792 | historical raw; no asserted assessment-year mapping |
| M29 | 1390 | True | final tax | 6425444792 | historical raw; no asserted assessment-year mapping |
| O29 | 1390 | True | paid | 6425444792 | historical raw; no asserted assessment-year mapping |
| Q29 | 1390 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S29 | 1390 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B30 | 1391 | True | year | 1391 | year label, not an amount |
| E30 | 1391 | True | declared profit/loss | -1180514176574 | historical raw; no asserted assessment-year mapping |
| G30 | 1391 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I30 | 1391 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K30 | 1391 | True | assessed tax | 350453304588 | historical raw; no asserted assessment-year mapping |
| M30 | 1391 | True | final tax | 0 | historical raw; no asserted assessment-year mapping |
| O30 | 1391 | True | paid | 350453304588 | historical raw; no asserted assessment-year mapping |
| Q30 | 1391 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S30 | 1391 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B31 | 1392 | True | year | 1392 | year label, not an amount |
| E31 | 1392 | True | declared profit/loss | -1121396035769 | historical raw; no asserted assessment-year mapping |
| G31 | 1392 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I31 | 1392 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K31 | 1392 | True | assessed tax | 1002894539540 | historical raw; no asserted assessment-year mapping |
| M31 | 1392 | True | final tax | 1452398571634 | historical raw; no asserted assessment-year mapping |
| O31 | 1392 | True | paid | 1452399000000 | historical raw; no asserted assessment-year mapping |
| Q31 | 1392 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S31 | 1392 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B32 | 1393 | True | year | 1393 | year label, not an amount |
| E32 | 1393 | True | declared profit/loss | -3141250127870 | historical raw; no asserted assessment-year mapping |
| G32 | 1393 | True | declared taxable income | 0 | historical raw; no asserted assessment-year mapping |
| I32 | 1393 | True | declared tax | 0 | historical raw; no asserted assessment-year mapping |
| K32 | 1393 | True | assessed tax | 160769379473 | historical raw; no asserted assessment-year mapping |
| M32 | 1393 | True | final tax | 196329989854 | historical raw; no asserted assessment-year mapping |
| O32 | 1393 | True | paid | 196329989854 | historical raw; no asserted assessment-year mapping |
| Q32 | 1393 | True | current payable | 0 | historical raw; no asserted assessment-year mapping |
| S32 | 1393 | True | comparative payable | 0 | historical raw; no asserted assessment-year mapping |
| B33 | 1394 | True | year | 1394 | year label, not an amount |
| E33 | 1394 | True | declared profit/loss | -728758 | assessment schedule; no asserted assessment-year mapping |
| G33 | 1394 | True | declared taxable income | 0 | assessment schedule; no asserted assessment-year mapping |
| I33 | 1394 | True | declared tax | 0 | assessment schedule; no asserted assessment-year mapping |
| K33 | 1394 | True | assessed tax | 71661 | assessment schedule; no asserted assessment-year mapping |
| M33 | 1394 | True | final tax | 71661 | assessment schedule; no asserted assessment-year mapping |
| O33 | 1394 | True | paid | 71661 | assessment schedule; no asserted assessment-year mapping |
| Q33 | 1394 | True | current payable | 0 | assessment schedule; no asserted assessment-year mapping |
| S33 | 1394 | True | comparative payable | 0 | assessment schedule; no asserted assessment-year mapping |
| B34 | 1395 | True | year | 1395 | year label, not an amount |
| E34 | 1395 | True | declared profit/loss | -184457 | assessment schedule; no asserted assessment-year mapping |
| G34 | 1395 | True | declared taxable income | 0 | assessment schedule; no asserted assessment-year mapping |
| I34 | 1395 | True | declared tax | 0 | assessment schedule; no asserted assessment-year mapping |
| K34 | 1395 | True | assessed tax | 211026 | assessment schedule; no asserted assessment-year mapping |
| M34 | 1395 | True | final tax | 167835 | assessment schedule; no asserted assessment-year mapping |
| O34 | 1395 | True | paid | 172786 | assessment schedule; no asserted assessment-year mapping |
| Q34 | 1395 | True | current payable | 0 | assessment schedule; no asserted assessment-year mapping |
| B35 | 1396 | True | year | 1396 | year label, not an amount |
| E35 | 1396 | True | declared profit/loss | -627055 | assessment schedule; no asserted assessment-year mapping |
| G35 | 1396 | True | declared taxable income | 0 | assessment schedule; no asserted assessment-year mapping |
| I35 | 1396 | True | declared tax | 0 | assessment schedule; no asserted assessment-year mapping |
| K35 | 1396 | True | assessed tax | 1506372 | assessment schedule; no asserted assessment-year mapping |
| M35 | 1396 | True | final tax | 1506372 | assessment schedule; no asserted assessment-year mapping |
| O35 | 1396 | True | paid | 86078 | assessment schedule; no asserted assessment-year mapping |
| Q35 | 1396 | True | current payable | 0 | assessment schedule; no asserted assessment-year mapping |
| S35 | 1396 | True | comparative payable | 0 | assessment schedule; no asserted assessment-year mapping |
| B36 | 1397 | True | year | 1397 | year label, not an amount |
| E36 | 1397 | True | declared profit/loss | -176228 | assessment schedule; no asserted assessment-year mapping |
| G36 | 1397 | True | declared taxable income | 0 | assessment schedule; no asserted assessment-year mapping |
| I36 | 1397 | True | declared tax | 0 | assessment schedule; no asserted assessment-year mapping |
| K36 | 1397 | True | assessed tax | 63673 | assessment schedule; no asserted assessment-year mapping |
| M36 | 1397 | True | final tax | 63673 | assessment schedule; no asserted assessment-year mapping |
| O36 | 1397 | True | paid | 0 | assessment schedule; no asserted assessment-year mapping |
| S36 | 1397 | True | comparative payable | 0 | assessment schedule; no asserted assessment-year mapping |
| W36 | 1397 | True | auxiliary | -1533875205634 | auxiliary column; no asserted ledger mapping |
| Y36 | 1397 | True | auxiliary | 602560079539 | auxiliary column; no asserted ledger mapping |
| B37 | 1398 | True | year | 1398 | year label, not an amount |
| E37 | 1398 | True | declared profit/loss | -1533874 | assessment schedule; no asserted assessment-year mapping |
| G37 | 1398 | True | declared taxable income | 0 | assessment schedule; no asserted assessment-year mapping |
| I37 | 1398 | True | declared tax | 0 | assessment schedule; no asserted assessment-year mapping |
| K37 | 1398 | True | assessed tax | 109388 | assessment schedule; no asserted assessment-year mapping |
| M37 | 1398 | True | final tax | 109388 | assessment schedule; no asserted assessment-year mapping |
| O37 | 1398 | True | paid | 109388 | assessment schedule; no asserted assessment-year mapping |
| Q37 | 1398 | True | current payable | 0 | assessment schedule; no asserted assessment-year mapping |
| S37 | 1398 | True | comparative payable | 0 | assessment schedule; no asserted assessment-year mapping |
| W37 | 1398 | True | auxiliary | 0 | auxiliary column; no asserted ledger mapping |
| Y37 | 1398 | True | auxiliary | 602560079539 | auxiliary column; no asserted ledger mapping |
| B38 | 1399 | False | year | 1399 | year label, not an amount |
| E38 | 1399 | False | declared profit/loss | 602559 | assessment schedule; no asserted assessment-year mapping |
| G38 | 1399 | False | declared taxable income | 602559 | assessment schedule; no asserted assessment-year mapping |
| I38 | 1399 | False | declared tax | 150640 | assessment schedule; no asserted assessment-year mapping |
| K38 | 1399 | False | assessed tax | 655233 | assessment schedule; no asserted assessment-year mapping |
| M38 | 1399 | False | final tax | 655233 | assessment schedule; no asserted assessment-year mapping |
| Q38 | 1399 | False | current payable | 655233 | assessment schedule; no asserted assessment-year mapping |
| S38 | 1399 | False | comparative payable | 655233 | assessment schedule; no asserted assessment-year mapping |
| B39 | 1400 | False | year | 1400 | year label, not an amount |
| E39 | 1400 | False | declared profit/loss | 603768 | assessment schedule; no asserted assessment-year mapping |
| G39 | 1400 | False | declared taxable income | 575958 | assessment schedule; no asserted assessment-year mapping |
| I39 | 1400 | False | declared tax | 143989 | assessment schedule; no asserted assessment-year mapping |
| K39 | 1400 | False | assessed tax | 794556 | assessment schedule; no asserted assessment-year mapping |
| M39 | 1400 | False | final tax | 651481 | assessment schedule; no asserted assessment-year mapping |
| Q39 | 1400 | False | current payable | 651481 | assessment schedule; no asserted assessment-year mapping |
| S39 | 1400 | False | comparative payable | 651481 | assessment schedule; no asserted assessment-year mapping |
| W39 | 1400 | False | auxiliary | 143989497757 | auxiliary column; no asserted ledger mapping |
| B40 | 1401 | False | year | 1401 | year label, not an amount |
| E40 | 1401 | False | declared profit/loss | -9521805 | assessment schedule; no asserted assessment-year mapping |
| G40 | 1401 | False | declared taxable income | 226321 | assessment schedule; no asserted assessment-year mapping |
| I40 | 1401 | False | declared tax | 56580 | assessment schedule; no asserted assessment-year mapping |
| K40 | 1401 | False | assessed tax | 2829369 | assessment schedule; no asserted assessment-year mapping |
| M40 | 1401 | False | final tax | 2829369 | assessment schedule; no asserted assessment-year mapping |
| Q40 | 1401 | False | current payable | 2829369 | assessment schedule; no asserted assessment-year mapping |
| S40 | 1401 | False | comparative payable | 2829369 | assessment schedule; no asserted assessment-year mapping |
| B41 | 1402 | False | year | 1402 | year label, not an amount |
| E41 | 1402 | False | declared profit/loss | -15709644 | assessment schedule; no asserted assessment-year mapping |
| K41 | 1402 | False | assessed tax | 149426 | assessment schedule; no asserted assessment-year mapping |
| M41 | 1402 | False | final tax | 149426 | assessment schedule; no asserted assessment-year mapping |
| O41 | 1402 | False | paid | 149426 | assessment schedule; no asserted assessment-year mapping |
| Q41 | 1402 | False | current payable | 0 | assessment schedule; no asserted assessment-year mapping |
| S41 | 1402 | False | comparative payable | 149426 | assessment schedule; no asserted assessment-year mapping |
| W41 | 1402 | False | auxiliary | 67486000000 | auxiliary column; no asserted ledger mapping |
| B42 | 1403 | False | year | 1403 | year label, not an amount |
| E42 | 1403 | False | declared profit/loss | -25439214 | assessment schedule; no asserted assessment-year mapping |
| K42 | 1403 | False | assessed tax | 4697329 | assessment schedule; no asserted assessment-year mapping |
| Q42 | 1403 | False | current payable | 4697329 | assessment schedule; no asserted assessment-year mapping |
| W42 | 1403 | False | auxiliary | 67486000000 | auxiliary column; no asserted ledger mapping |
| B43 | 1404 | False | year | 1404 | year label, not an amount |
| E43 | 1404 | False | declared profit/loss | -74671569 | assessment schedule; no asserted assessment-year mapping |
| I43 | 1404 | False | declared tax | 0 | assessment schedule; no asserted assessment-year mapping |
| Q43 | 1404 | False | current payable | 0 | assessment schedule; no asserted assessment-year mapping |
| Q44 |  | False | current payable | 8833412 | ledger note 21, 1404; sign reversed / 1e6, half-up |
| S44 |  | False | comparative payable | 4285509 | ledger note 21, 1403; sign reversed / 1e6, half-up |

## Findings and limits

- Q44=8,833,412 and S44=4,285,509 reconcile independently to note 21 statement balances. This proves two closing totals, not their assessment-year allocation.
- Account 388519 also has note 13 rows with nonzero debit/credit. The assertion that this account has no movements is false; only its note 21 summary rows lack them. Note 13 is classified as VAT prepayments, so its turnover must not be relabelled as income-tax payments without a documented bridge.
- Hidden historical rows repeat years (1388–1393); O24 and O31 differ (1,227,150,992,000 vs 1,452,399,000,000). They are not interchangeable copies and must not be summed as one schedule.
- All inspected grid values are constants in the workbook. Zero cells are not evidence of a derivation; neither are copied comparative cells.
- No layout is published and no matrix gain is claimed. Remaining cells require a documented tax-assessment-year mapping or an authorised assessment schedule. This query does not prove that every possible ledger reconstruction is impossible.
