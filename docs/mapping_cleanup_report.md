# WO-A Task A — mapping cleanup

ready for review

## Re-derived facts and deviations
- Mapping stored dimensions: [505, 18]; nonblank data rows: 497; meaningful columns: 12; actual formulas: 0.
- subnote_code is empty: source provides a subnote title and text formula key, not an authoritative subnote code. No code inferred.
- cap_class retains normalized source classification; no inferred Current/Capital mapping in Task A.
- Original note/title text retained; comparison codes use Arabic/Persian normalization only. note_raw preserves source note number text.
- Exact duplicate nonblank mapping rows: 0.
- Original type values: ['E', 'E2', 'O', 'OE', 'Oe', 'e'].

## Status counts
- EquityOnly: 2
- Mapped: 480
- NoNote_PairedZeroNet: 4
- Unresolved: 11

## Ledger facts (raw XML decimal precision; blanks contribute no movement)
```json
{
  "source_1403.xlsx": {
    "rows": 204175,
    "nonzero_movement_rows": 204119,
    "years": [
      "1402",
      "1403"
    ],
    "account_type_keys": 803,
    "duplicate_key_groups": 2807,
    "max_group": 370,
    "closing_total": "0",
    "closing_by_year": {
      "1402": "0",
      "1403": "0"
    },
    "identity_delta_rows": [],
    "absolute_delta": "0"
  },
  "source_1404.xlsx": {
    "rows": 252898,
    "nonzero_movement_rows": 252779,
    "years": [
      "1403",
      "1404"
    ],
    "account_type_keys": 692,
    "duplicate_key_groups": 5687,
    "max_group": 370,
    "closing_total": "0",
    "closing_by_year": {
      "1403": "0",
      "1404": "0"
    },
    "identity_delta_rows": [
      {
        "row": "121669",
        "year": "1404",
        "account": "8519",
        "delta": "4697329586452"
      },
      {
        "row": "121670",
        "year": "1404",
        "account": "8491",
        "delta": "-4697329586452"
      },
      {
        "row": "121671",
        "year": "1404",
        "account": "8331",
        "delta": "-20909528168795"
      },
      {
        "row": "121672",
        "year": "1404",
        "account": "8199",
        "delta": "20909528168795"
      },
      {
        "row": "157241",
        "year": "1404",
        "account": "8512",
        "delta": "10000000000000"
      },
      {
        "row": "207127",
        "year": "1404",
        "account": "8490",
        "delta": "-10000000000000"
      }
    ],
    "absolute_delta": "71213715510494"
  }
}
```

## Unresolved mapping rows and matching closing balances
No Unresolved rows are dropped or zeroed. Match includes supplied type/T1/T4/capital discriminator; blank discriminator is wildcard.
| source row | account | type | T1 | T4 | capital | ledger | year | matching closing rial | all types account closing rial |
|---|---|---|---|---|---|---|---|---|---|
| 273 | 8501 | E |  |  |  | source_1403.xlsx | 1402 | 0 | -34069826000000 |
| 273 | 8501 | E |  |  |  | source_1403.xlsx | 1403 | 0 | -20000000000000 |
| 273 | 8501 | E |  |  |  | source_1404.xlsx | 1403 | 0 | -20000000000000 |
| 273 | 8501 | E |  |  |  | source_1404.xlsx | 1404 | 0 | -20000000000000 |
| 434 | 8161 | O |  | 4525 |  | source_1403.xlsx | 1402 | 0 | 8638927726850 |
| 434 | 8161 | O |  | 4525 |  | source_1403.xlsx | 1403 | 0 | -1500954586806 |
| 434 | 8161 | O |  | 4525 |  | source_1404.xlsx | 1403 | 0 | -1500954586806 |
| 434 | 8161 | O |  | 4525 |  | source_1404.xlsx | 1404 | 0 | -4207848852433 |
| 435 | 8161 | O |  | 4599 |  | source_1403.xlsx | 1402 | 61331895200306 | 8638927726850 |
| 435 | 8161 | O |  | 4599 |  | source_1403.xlsx | 1403 | 104674073357226 | -1500954586806 |
| 435 | 8161 | O |  | 4599 |  | source_1404.xlsx | 1403 | 104674073357226 | -1500954586806 |
| 435 | 8161 | O |  | 4599 |  | source_1404.xlsx | 1404 | 146705862980690 | -4207848852433 |
| 436 | 8161 | O |  | 4501 |  | source_1403.xlsx | 1402 | -71197147941092 | 8638927726850 |
| 436 | 8161 | O |  | 4501 |  | source_1403.xlsx | 1403 | -126380172611550 | -1500954586806 |
| 436 | 8161 | O |  | 4501 |  | source_1404.xlsx | 1403 | -126380172611550 | -1500954586806 |
| 436 | 8161 | O |  | 4501 |  | source_1404.xlsx | 1404 | -190861892539412 | -4207848852433 |
| 438 | 8161 | O |  | 4586 |  | source_1403.xlsx | 1402 | 6332741203788 | 8638927726850 |
| 438 | 8161 | O |  | 4586 |  | source_1403.xlsx | 1403 | 16236115188302 | -1500954586806 |
| 438 | 8161 | O |  | 4586 |  | source_1404.xlsx | 1403 | 16236115188302 | -1500954586806 |
| 438 | 8161 | O |  | 4586 |  | source_1404.xlsx | 1404 | 34205848396640 | -4207848852433 |
| 441 | 8161 | O |  | 4519 |  | source_1403.xlsx | 1402 | 0 | 8638927726850 |
| 441 | 8161 | O |  | 4519 |  | source_1403.xlsx | 1403 | 0 | -1500954586806 |
| 441 | 8161 | O |  | 4519 |  | source_1404.xlsx | 1403 | 0 | -1500954586806 |
| 441 | 8161 | O |  | 4519 |  | source_1404.xlsx | 1404 | 0 | -4207848852433 |
| 442 | 8161 | O |  | 4555 |  | source_1403.xlsx | 1402 | 2823251430312 | 8638927726850 |
| 442 | 8161 | O |  | 4555 |  | source_1403.xlsx | 1403 | 4216385091060 | -1500954586806 |
| 442 | 8161 | O |  | 4555 |  | source_1404.xlsx | 1403 | 4216385091060 | -1500954586806 |
| 442 | 8161 | O |  | 4555 |  | source_1404.xlsx | 1404 | 6694684331528 | -4207848852433 |
| 467 | 8161 | O |  | 4509 |  | source_1403.xlsx | 1402 | -517524479 | 8638927726850 |
| 467 | 8161 | O |  | 4509 |  | source_1403.xlsx | 1403 | -512239062 | -1500954586806 |
| 467 | 8161 | O |  | 4509 |  | source_1404.xlsx | 1403 | -512239062 | -1500954586806 |
| 467 | 8161 | O |  | 4509 |  | source_1404.xlsx | 1404 | -512239062 | -4207848852433 |
| 480 | 8161 | O |  | 4535 |  | source_1403.xlsx | 1402 | 708031165610 | 8638927726850 |
| 480 | 8161 | O |  | 4535 |  | source_1403.xlsx | 1403 | 1253195033886 | -1500954586806 |
| 480 | 8161 | O |  | 4535 |  | source_1404.xlsx | 1403 | 1253195033886 | -1500954586806 |
| 480 | 8161 | O |  | 4535 |  | source_1404.xlsx | 1404 | 3218104062121 | -4207848852433 |
| 483 | 8161 | O |  | 4566 |  | source_1403.xlsx | 1402 | 1228941076 | 8638927726850 |
| 483 | 8161 | O |  | 4566 |  | source_1403.xlsx | 1403 | 403941076 | -1500954586806 |
| 483 | 8161 | O |  | 4566 |  | source_1404.xlsx | 1403 | 403941076 | -1500954586806 |
| 483 | 8161 | O |  | 4566 |  | source_1404.xlsx | 1404 | 37392768433 | -4207848852433 |
| 492 | 8161 | O |  | 4529 |  | source_1403.xlsx | 1402 | 517524479 | 8638927726850 |
| 492 | 8161 | O |  | 4529 |  | source_1403.xlsx | 1403 | 512239062 | -1500954586806 |
| 492 | 8161 | O |  | 4529 |  | source_1404.xlsx | 1403 | 512239062 | -1500954586806 |
| 492 | 8161 | O |  | 4529 |  | source_1404.xlsx | 1404 | 512239062 | -4207848852433 |

## Multi-note keys and discriminators
| account/type | notes | varying discriminators | unique refined key |
|---|---|---|---|
| ('8161', 'O') | ['-', '10', '13', '19-1'] | ['t1_code', 't4_code', 'cap_class'] | True |
| ('8501', 'E') | ['--', '16'] | [] | False |

## Coverage and exclusive row classes
Classes are mapping disposition, not authorization to post financial output. Ambiguous matched statuses stay Unresolved.
Every nonzero row is assigned exactly once; ledger accounts absent from mapping remain Unresolved unless pack-excluded.
- source_1403.xlsx: mapping codes absent: ['8143', '8193', '8194', '8448', '8487', '8553', '8873', '8879']; ledger codes absent: [].
- source_1403.xlsx: nonzero row classes {'EquityOnly': 115, 'Mapped': 185717, 'NoNote_PairedZeroNet': 11918, 'Unresolved': 6369}; total=204119; exclusive=True.
- source_1404.xlsx: mapping codes absent: ['1101', '1504', '8416', '8643']; ledger codes absent: ['8184', '8260', '8488', '8724', '8767', '8769', '8874', '8999'].
- source_1404.xlsx: nonzero row classes {'EquityOnly': 70, 'ExcludedSystem': 2, 'Mapped': 229477, 'NoNote_PairedZeroNet': 15671, 'Unresolved': 7559}; total=252779; exclusive=True.
- Shared year 1403: 425 account/type keys; mismatches=0.
- financial_1402.xlsx: actual Excel formulas=0; no statement logic inferred.
- financial_1403.xlsx: actual Excel formulas=0; no statement logic inferred.
- financial_1404.xlsx: actual Excel formulas=0; no statement logic inferred.

## Differences from supplied verified-facts list
- Stored mapping extent differs from meaningful table (505x18 versus497 data rows/12 populated columns).
- Raw XML balance checks, duplicate groups, unmapped accounts and source types above are authoritative for these exact input hashes; differences from work-order estimates are NOT silently reconciled.
- In particular account8501 placeholder typeE does not match ledger typeO. Both matched-type and all-types account balances are shown; nonzero amounts remain Unresolved, not suppressed.
- Classification is exclusive disposition only, NOT proof that refined mapping keys identify exactly one note. Overlapping/wildcard mapping rules are not resolved by invention.

## Existing protected hashes unchanged
- `eca2ddd234433245ca681e32f55d92003f899ca329e7235d2d5df3966163f3e2` `data/auditor_reports/auditor_1402.pdf`
- `1c67ca03fa3addb834e7764f6de0c7e7d7853c47603f08670932148e16645d69` `data/auditor_reports/auditor_1403.pdf`
- `b6ad99d5efacc403c4837a52326f32af62ee02dc9621ce7443389139bcc617cf` `data/auditor_reports/auditor_1404.pdf`
- `8b3f94389e61b76775e00b8bec8b9e241f7cce5097505c61199574855adae574` `data/mappings/mapping_1404.xlsx`
- `84571b9ad3ef441860cefec706ecd76b457654913f252097a678262ff4a231c0` `data/mappings/mapping_1404_clean.csv`
- `df40940eba3d286f82df364bc84e14cd6796ab3e1f8c4fff658408182282f4ef` `data/official_statements/financial_1402.xlsx`
- `aeb279a3a01058b6998b998a2a44cf68b48a1081f477b87e271ceb2984d23abe` `data/official_statements/financial_1403.xlsx`
- `f764e3b6a2b6135997248bfad0b5a60edc9be9ed3dfef8631096c50713552bd3` `data/official_statements/financial_1404.xlsx`
- `747fae7b8de9866dfbb45ce3a983584a8ac832def59f2c65874302f0f87cbb22` `data/source_ledgers/source_1403.xlsx`
- `5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044` `data/source_ledgers/source_1404.xlsx`
- `3c609e574883b252248d839bd1340ec9232a49d008a58c48a4d13143d19129aa` `data/templates/audit_organization_sample.pdf`
- `e14a7feb80a216d79ed9cb6dde2b0df3e55317f3da6b26efc77f7118f4702b6f` `samples/Aram_Pilot_Input_and_Mapping_Template_v0.1.xlsx`

## Source caveats
- Formula-string columns remain uninterpreted text keys; no financial rules inferred.
- NoNote pairing tested using all types in each source year; per-row unmapped/multiple-status matches remain explicit Unresolved.
- Missing balances in source XML are not invented source zeros; only aggregation treats absence as no contribution.
- Existing files checked by SHA-256; only new cleaned CSV added under data/.
