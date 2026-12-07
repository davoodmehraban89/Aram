# Counterparty notes 18-1-2 / 18-1-3 — independent reprobe

Reproduce: `python tools/audit_counterparty_notes.py > docs/analysis/COUNTERPARTY_REPROBE_1404.md`

- `data/source_ledgers/source_1404.xlsx` SHA-256 `5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044`
- `data/official_statements/financial_1404.xlsx` SHA-256 `f764e3b6a2b6135997248bfad0b5a60edc9be9ed3dfef8631096c50713552bd3`

Scope: sheet 25 (23 parties, 46 cells) and 26 (20 parties, 40 cells), G=current 1404 / I=comparative 1403, million rials. Query ledger note 12-1, year, T2_CODE (column N), aggregate statement balance (Z) by AccountId (J). Year is G in the source; do not confuse source coordinates with target coordinates.

Candidates, all **analytical only**: A = negate sum of all accounts; B = negate minimum account total; C = negate sum of negative account totals. Round each final candidate half-up to MR, without global residual allocation. Missing source stays MISSING, never zero. None is an approved accounting selection rule.

## Sheet 25

Exact matches A/B/C: **29/46**, **38/46**, **42/46**.

| cell | year | T2_CODE | unit | official | A | B | C | C status | provenance / raw account totals (rial) |
|---|---|---|---|---:|---:|---:|---:|---|---|
| G8 | 1404 | 22200000000829 | MR | 1810548 | 1810548 | 1810548 | 1810548 | MATCH | analytical ledger probe only; 148350: -1810548272343; 178447: 0; 188794: 0; 188795: 0 |
| I8 | 1403 | 22200000000829 | MR | 803026 | 803026 | 803026 | 803026 | MATCH | analytical ledger probe only; 148350: -803026236672; 188794: 0; 188795: 0 |
| G9 | 1404 | 22200000000860 | MR | 585826 | 585826 | 585826 | 585826 | MATCH | analytical ledger probe only; 148350: -585825961018; 148630: 0; 178447: 0; 188794: 0; 188795: 0 |
| I9 | 1403 | 22200000000860 | MR | 0 | -1057600 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 1057599751068; 148630: 0; 178447: 0; 188794: 0; 188795: 0 |
| G10 | 1404 | 22200000000828 | MR | 478086 | 478086 | 478086 | 526161 | VALUE_DIFF | analytical ledger probe only; 148350: -478085792202; 188794: -48075000000; 188795: 48075000000 |
| I10 | 1403 | 22200000000828 | MR | 290184 | 290184 | 290184 | 290184 | MATCH | analytical ledger probe only; 148350: -290183835255; 188794: 0; 188795: 0 |
| G11 | 1404 | 22200000000806 | MR | 91048 | 91048 | 91048 | 91048 | MATCH | analytical ledger probe only; 148350: -91048188196; 178447: 0 |
| I11 | 1403 | 22200000000806 | MR | 0 | -4613 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 4612579024; 148666: 0 |
| G12 | 1404 | 22200000000827 | MR | 62805 | 62805 | 62805 | 62805 | MATCH | analytical ledger probe only; 148350: -62805494163; 178447: 0; 188794: 0; 188795: 0 |
| I12 | 1403 | 22200000000827 | MR | 15940 | 15940 | 15940 | 15940 | MATCH | analytical ledger probe only; 148350: -15939950035; 148687: 0 |
| G13 | 1404 | 22200000000826 | MR | 58824 | 58824 | 58824 | 58824 | MATCH | analytical ledger probe only; 148350: -58824059061 |
| I13 | 1403 | 22200000000826 | MR | 48678 | 48678 | 48678 | 48678 | MATCH | analytical ledger probe only; 148350: -48678100455; 188794: 0; 188795: 0 |
| G14 | 1404 | 22200000000801 | MR | 55191 | 55191 | 55191 | 55191 | MATCH | analytical ledger probe only; 148350: -55190842025 |
| I14 | 1403 | 22200000000801 | MR | 49006 | 49006 | 49006 | 49006 | MATCH | analytical ledger probe only; 148350: -49005814985 |
| G15 | 1404 | 22200000000864 | MR | 45164 | 45164 | 45164 | 45164 | MATCH | analytical ledger probe only; 148350: -45163771410 |
| I15 | 1403 | 22200000000864 | MR | 7741 | 7741 | 7741 | 7741 | MATCH | analytical ledger probe only; 148350: -7741191194; 148633: 0 |
| G16 | 1404 | 22200000000837 | MR | 13816 | 13816 | 13816 | 13816 | MATCH | analytical ledger probe only; 148350: -13816131803 |
| I16 | 1403 | 22200000000837 | MR | 372 | 372 | 372 | 372 | MATCH | analytical ledger probe only; 148350: -372371427; 148637: 0 |
| G17 | 1404 | 22200000000805 | MR | 12262 | 12106 | 12262 | 12262 | MATCH | analytical ledger probe only; 148350: -12262491229; 178447: 156345240 |
| I17 | 1403 | 22200000000805 | MR | 0 | -5121 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 4965022160; 148665: 0; 178447: 156345240; 188794: 0; 188795: 0 |
| G18 | 1404 | 22200000000807 | MR | 11489 | 11489 | 11489 | 11489 | MATCH | analytical ledger probe only; 148350: -11489252972 |
| I18 | 1403 | 22200000000807 | MR | 5533 | 5533 | 5533 | 5533 | MATCH | analytical ledger probe only; 148350: -5532688751; 188794: 0; 188795: 0 |
| G19 | 1404 | 22200000000816 | MR | 4065 | 4065 | 4065 | 4065 | MATCH | analytical ledger probe only; 148350: -4065026512; 178447: 0 |
| I19 | 1403 | 22200000000816 | MR | 5731 | 5722 | 5731 | 5731 | MATCH | analytical ledger probe only; 148350: -5730617212; 178447: 8800000; 188794: 0; 188795: 0 |
| G20 | 1404 | 22200000000834 | MR | 3065 | 3065 | 3065 | 3065 | MATCH | analytical ledger probe only; 148350: -3064503123 |
| I20 | 1403 | 22200000000834 | MR | 0 | -197 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 197308527; 148671: 0 |
| G21 | 1404 | 22200000000814 | MR | 1663 | 1663 | 1663 | 1663 | MATCH | analytical ledger probe only; 148350: -1663472552 |
| I21 | 1403 | 22200000000814 | MR | 2625 | 2625 | 2625 | 2625 | MATCH | analytical ledger probe only; 148350: -2624600000; 148674: 0 |
| G22 | 1404 | 22200000000822 | MR | 1562 | 1562 | 1562 | 1562 | MATCH | analytical ledger probe only; 148350: -1562233866 |
| I22 | 1403 | 22200000000822 | MR | 2833 | 2833 | 2833 | 2833 | MATCH | analytical ledger probe only; 148350: -2832606611 |
| G23 | 1404 | 22200000000824 | MR | 970 | 969 | 969 | 969 | VALUE_DIFF | analytical ledger probe only; 148350: -968785249 |
| I23 | 1403 | 22200000000824 | MR | 0 | -1526 | -1526 | 0 | MATCH | analytical ledger probe only; 148350: 1526172266 |
| G24 | 1404 | 22200000000825 | MR | 344 | 343 | 343 | 343 | VALUE_DIFF | analytical ledger probe only; 148350: -343416648 |
| I24 | 1403 | 22200000000825 | MR | 0 | -878 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 877891432; 148685: 0 |
| G25 | 1404 | 22200000000804 | MR | 0 | -6805 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 6804702129; 178447: 0 |
| I25 | 1403 | 22200000000804 | MR | 49275 | 49275 | 49275 | 49275 | MATCH | analytical ledger probe only; 148350: -49275154574; 148664: 0; 188794: 0; 188795: 0 |
| G26 | 1404 | 22200000000818 | MR | 0 | -2383 | -2383 | 0 | MATCH | analytical ledger probe only; 148350: 2382723906 |
| I26 | 1403 | 22200000000818 | MR | 13518 | 13518 | 13518 | 13518 | MATCH | analytical ledger probe only; 148350: -13517609118 |
| G27 | 1404 | 22200000000823 | MR | 0 | -525 | 0 | 0 | MATCH | analytical ledger probe only; 148350: 525322283; 178447: 0 |
| I27 | 1403 | 22200000000823 | MR | 2413 | 2413 | 2413 | 2413 | MATCH | analytical ledger probe only; 148350: -2412573861; 148683: 0 |
| G28 | 1404 | 22200000000815 | MR | 0 | -7018 | -7018 | 0 | MATCH | analytical ledger probe only; 148350: 7017573502 |
| I28 | 1403 | 22200000000815 | MR | 1683 | 1683 | 1683 | 1683 | MATCH | analytical ledger probe only; 148350: -1683372281; 148675: 0 |
| G29 | 1404 | 22200000000838 | MR | 0 | -5041 | -5041 | 0 | MATCH | analytical ledger probe only; 148350: 5040519877 |
| I29 | 1403 | 22200000000838 | MR | 301 | 301 | 301 | 301 | MATCH | analytical ledger probe only; 148350: -300876302; 148638: 0 |
| G30 | 1404 | 22200000000821 | MR | 0 | -1064 | -1064 | 0 | MATCH | analytical ledger probe only; 148350: 1064425697 |
| I30 | 1403 | 22200000000821 | MR | 296 | 298 | 298 | 298 | VALUE_DIFF | analytical ledger probe only; 148350: -297850776; 148681: 0 |
## Sheet 26

Exact matches A/B/C: **32/40**, **35/40**, **37/40**.

| cell | year | T2_CODE | unit | official | A | B | C | C status | provenance / raw account totals (rial) |
|---|---|---|---|---:|---:|---:|---:|---|---|
| G7 | 1404 | 22300000158424 | MR | 4455797 | 4455797 | 4455797 | 4455797 | MATCH | analytical ledger probe only; 158360: -4455797244580 |
| I7 | 1403 | 22300000158424 | MR | 976485 | 976485 | 976485 | 976485 | MATCH | analytical ledger probe only; 158360: -976484995861; 158424: 0 |
| G8 | 1404 | 22300000158403 | MR | 125249 | 125249 | 125249 | 125249 | MATCH | analytical ledger probe only; 158360: -125249058021; 178447: 0 |
| I8 | 1403 | 22300000158403 | MR | 123872 | 123872 | 123872 | 123872 | MATCH | analytical ledger probe only; 158360: -123872194803 |
| G9 | 1404 | 22300000158415 | MR | 82082 | 82082 | 82082 | 82082 | MATCH | analytical ledger probe only; 158360: -82081569358 |
| I9 | 1403 | 22300000158415 | MR | 51974 | 51974 | 51974 | 51974 | MATCH | analytical ledger probe only; 158360: -51974460696 |
| G10 | 1404 | 22300000158397 | MR | 56161 | 56161 | 56161 | 56161 | MATCH | analytical ledger probe only; 158360: -56160500000 |
| I10 | 1403 | 22300000158397 | MR | 174818 | 174818 | 174818 | 174818 | MATCH | analytical ledger probe only; 158360: -174817510700 |
| G11 | 1404 | 22300000158401 | MR | 32224 | 32224 | 32224 | 32224 | MATCH | analytical ledger probe only; 158360: -32224039738 |
| I11 | 1403 | 22300000158401 | MR | 28692 | 28692 | 28692 | 28692 | MATCH | analytical ledger probe only; 158360: -28691893212 |
| G12 | 1404 | 22300000158692 | MR | 16888 | 15833 | 16888 | 16888 | MATCH | analytical ledger probe only; 158360: -16888198668; 178447: 1055052900 |
| I12 | 1403 | 22300000158692 | MR | 3405 | 3405 | 3405 | 3405 | MATCH | analytical ledger probe only; 158360: -3404918709 |
| G13 | 1404 | 22300000158394 | MR | 13151 | 13151 | 13151 | 13151 | MATCH | analytical ledger probe only; 158360: -13151000000 |
| I13 | 1403 | 22300000158394 | MR | 0 | 0 | 0 | 0 | MATCH | analytical ledger probe only; 158360: 0 |
| G14 | 1404 | 22300000158691 | MR | 7542 | 7542 | 7542 | 7542 | MATCH | analytical ledger probe only; 158360: -7542088622 |
| I14 | 1403 | 22300000158691 | MR | 7542 | 7542 | 7542 | 7542 | MATCH | analytical ledger probe only; 158360: -7542088622 |
| G15 | 1404 | 22300000158694 | MR | 4238 | 4238 | 4238 | 4238 | MATCH | analytical ledger probe only; 158360: -4238026972 |
| I15 | 1403 | 22300000158694 | MR | 3897 | 3897 | 3897 | 3897 | MATCH | analytical ledger probe only; 158360: -3896535360 |
| G16 | 1404 | 22300000158413 | MR | 2168 | 2168 | 2168 | 2168 | MATCH | analytical ledger probe only; 158360: -2168296099 |
| I16 | 1403 | 22300000158413 | MR | 2227 | 2227 | 2227 | 2227 | MATCH | analytical ledger probe only; 158360: -2227474211 |
| G17 | 1404 | 22300000158431 | MR | 1063 | 1063 | 1063 | 1063 | MATCH | analytical ledger probe only; 158360: -1062918728 |
| I17 | 1403 | 22300000158431 | MR | 1062 | 1063 | 1063 | 1063 | VALUE_DIFF | analytical ledger probe only; 158360: -1062918728 |
| G18 | 1404 | 22300000158624 | MR | 1048 | 1048 | 1048 | 1048 | MATCH | analytical ledger probe only; 158360: -1048106593 |
| I18 | 1403 | 22300000158624 | MR | 1288 | 1288 | 1288 | 1288 | MATCH | analytical ledger probe only; 158360: -1287927080 |
| G19 | 1404 | 22300000158419 | MR | 679 | 0 | 679 | 679 | MATCH | analytical ledger probe only; 158360: -679036963; 158419: 679036963 |
| I19 | 1403 | 22300000158419 | MR | 485 | 485 | 485 | 485 | MATCH | analytical ledger probe only; 158360: -484668382 |
| G20 | 1404 | 22300000158412 | MR | 351 | 351 | 351 | 351 | MATCH | analytical ledger probe only; 158360: -350683298 |
| I20 | 1403 | 22300000158412 | MR | 2000 | 2000 | 2000 | 2000 | MATCH | analytical ledger probe only; 158360: -1999633043; 158412: 0 |
| G21 | 1404 | 22300000158697 | MR | 240 | 240 | 240 | 240 | MATCH | analytical ledger probe only; 158360: -239674178 |
| I21 | 1403 | 22300000158697 | MR | 40 | 40 | 40 | 40 | MATCH | analytical ledger probe only; 158360: -39754819 |
| G22 | 1404 | 22300000158698 | MR | 167 | 167 | 167 | 167 | MATCH | analytical ledger probe only; 158360: -167340510 |
| I22 | 1403 | 22300000158698 | MR | 0 | MISSING | MISSING | MISSING | MISSING | analytical ledger probe only; no source |
| G23 | 1404 | 22300000158414 | MR | 166 | 166 | 166 | 166 | MATCH | analytical ledger probe only; 158360: -166376036 |
| I23 | 1403 | 22300000158414 | MR | 0 | -5274 | 0 | 0 | MATCH | analytical ledger probe only; 158360: 5273559506; 158414: 0 |
| G24 | 1404 | 22300000158696 | MR | 33 | 32 | 32 | 32 | VALUE_DIFF | analytical ledger probe only; 158360: -32372665 |
| I24 | 1403 | 22300000158696 | MR | 264 | 264 | 264 | 264 | MATCH | analytical ledger probe only; 158360: -263907905; 178447: 0 |
| G25 | 1404 | 22300000158402 | MR | 0 | -158174 | -158174 | 0 | MATCH | analytical ledger probe only; 158360: 158174211095 |
| I25 | 1403 | 22300000158402 | MR | 136411 | 136411 | 136411 | 136411 | MATCH | analytical ledger probe only; 158360: -136411098152 |
| G26 | 1404 | 22300000158695 | MR | 0 | -1137 | -1137 | 0 | MATCH | analytical ledger probe only; 158360: 1136692703 |
| I26 | 1403 | 22300000158695 | MR | 344 | 344 | 344 | 344 | MATCH | analytical ledger probe only; 158360: -343989231; 158695: 0 |

## Disposition

- Source absence is **not** established for these party tables; the dimension exists. Selection by sign is a hypothesis, not accounting evidence. Do not pick a rule solely to maximise parity.
- No engine/layout/fixture/denominator changed. Before/after production matrix is unchanged: 1009/3485 (الف), 1032/5357 (ب), tested current statement cells 28/28. Both tables remain without a published engine layout; the numbers above are NOT new derived-cell counts.
- Sheet 26 C has two nonmissing value differences (I17 and G24) and one missing comparative source (I22). This does not reproduce the old claimed three residual coordinates; that historical result must not be treated as verified. Rounding/account selection definitions matter.
- To publish a pack rule, document the account selection/netting basis, period-specific membership, missing-source policy, rounding and subtotal policy with independent evidence. No zero is fabricated for the absent 1403 T2_CODE 22300000158698.
