# A05 — Financial decision package (unresolved source evidence)

## Verified scope and status

- Base: `5e2ec271d66816a017f954ea35ea3be6a51b8cb3` (PR #168). Technical reproduction complete locally; financial resolution **BLOCKED**, not approved.
- Decision-maker: project owner / authorised accounting authority. No correction, waiver, tolerance, ledger reclassification, tag or release is made by this package.
- Source: `data/source_ledgers/source_1404.xlsx`, sheet `Source`, year 1404, SHA-256 `5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044`.
- Independent raw-year scan: **131,282** rows, exactly six nonzero C-01 residuals. Tolerant production parsing yields **131,280** records for 1404: rows 121655 and 121656 lack ACCOUNT_NAME and are reported as skipped. The other two skipped rows, 23/24, belong to the other period. Thus the registry parsed-row denominator is not the raw-year count; no denominator was changed.

## Exact six-row decision register

Unit: integer rials. `blank` is an empty source cell, not a recorded zero. For C-01 arithmetic only, blanks are treated as zero. Coordinates are 1-based Excel references: T=OPENING, U=Debit, V=Credit, X=CLOSING. Residual = T + U − V − X.

| Source row | account_full_code (kol + account) | T / opening | U / debit | V / credit | X / closing | residual rial |
|---:|---|---|---|---|---|---:|
| 121669 | 388519 | `T121669`: blank | `U121669`: blank | `V121669`: blank | `X121669`: -4697329586452 | 4697329586452 |
| 121670 | 568491 | `T121670`: 0 | `U121670`: blank | `V121670`: 0 | `X121670`: 4697329586452 | -4697329586452 |
| 121671 | 818331 | `T121671`: 0 | `U121671`: 0 | `V121671`: 0 | `X121671`: 20909528168795 | -20909528168795 |
| 121672 | 368199 | `T121672`: 0 | `U121672`: 0 | `V121672`: 0 | `X121672`: -20909528168795 | 20909528168795 |
| 157241 | 328512 | `T157241`: blank | `U157241`: blank | `V157241`: blank | `X157241`: -10000000000000 | 10000000000000 |
| 207127 | 578490 | `T207127`: 0 | `U207127`: blank | `V207127`: 0 | `X207127`: 10000000000000 | -10000000000000 |

- Row 121671 is a critical identity distinction: raw AccountId (column J) is `811225`, while the importer/registry full code is `81` + `8331` = `818331`. Do not use AccountId and account_full_code interchangeably.
- The six residuals form three offsetting pairs, but zero net across pairs does **not** satisfy the row-level C-01 equation.

## Required financial decisions and evidence

For **each** row above provide:
1. A signed/authorised corrected ledger extract or source adjustment document identifying this workbook hash, Source row, account identity, year and related offsetting entry.
2. Exact intended opening, debit, credit and closing in rials, plus justification/effective date and source-document coordinates. Do not infer missing debit/credit from the desired closing.
3. If an exception rather than a source correction is requested, an explicit accounting decision, scope and reason. This package does not implement an exception path: existing C-01 stays ERROR and blocking. Any source change still requires an approved data-change work order, before/after hashes and recovery plan.

## Tax allocation request (20-2)

- Only `28!Q44=8,833,412` and `28!S44=4,285,509` million rials are independently reconciled in the present grid scope. See [209-cell witness](TAX_GRID_20_2.md).
- For each additional tax cell, supply an authorised assessment schedule or tax-system report with assessment year, amount type (declared profit/taxable income/declared tax/assessed/final/paid/payable), reporting period, unit, sign, document date/ID and the exact target workbook coordinate.
- Account `388519` under note `13` has VAT-prepayment-labelled turnover; note `21` contains income-tax-payable summaries with blank/zero movements. A documented classification/assessment-year bridge is required before one may feed the other.
- Preserve hidden rows, repeated years and raw-rial versus million-rial distinctions. Do not sum duplicate historical schedules or apply a global rounding rule. No new tax cell is emitted by this package.

## Technical refusal evidence

- `pytest tests/test_c01_exceptions_r5.py tests/test_approval_gate.py tests/test_official_fixtures.py -o addopts="" -q`: **31 passed**. Includes fixture-provenance rejection on a complete control-clean year and audited refusal, rather than treating copied official inputs as real evidence.
- Independent XLSX scan compared all six raw T/U/V/X cells and residuals to the registry (not merely reconstructed arithmetic from the registry). Hash matches.
- Separate temporary SQLite service reproduction inserted these six unrepaired rows with original source row identifiers and amounts; `approve_year` returned approved=False with C-01 affected exactly these six rows, retained Draft status and wrote an audit entry whose hash chain verifies. Other controls can also block this intentionally incomplete test year; no claim is made that C-01 is its only error.
- No live company database or reference workbook was written. No Windows/offline acceptance test was run in this task.

## Reproduce raw-source verification

Run using the backend environment from repository root:

```python
import json, hashlib
from pathlib import Path
from openpyxl import load_workbook
d = json.loads(Path("docs/c01_exceptions.json").read_text())
p = Path(d["source"]["file"])
assert hashlib.sha256(p.read_bytes()).hexdigest() == d["source"]["sha256"]
wb = load_workbook(p, read_only=True, data_only=True)
bad = {}
for n, row in enumerate(wb["Source"].iter_rows(min_row=3, values_only=True), 3):
    if row[6] != 1404:
        continue
    values = [row[i] or 0 for i in (19, 20, 21, 23)]
    residual = values[0] + values[1] - values[2] - values[3]
    if residual:
        bad[n] = (values, residual)
wb.close()
assert set(bad) == {e["source_row"] for e in d["exceptions"]}
for e in d["exceptions"]:
    assert bad[e["source_row"]] == ([e[k] for k in ("opening", "debit", "credit", "closing")], e["residual"])
print("Six source exceptions independently confirmed; financial resolution still blocked")
```

## Completion distinction

| Work | Acceptance evidence | Open item | Integration state |
|---|---|---|---|
| Technical C-01/source reproduction | Six raw-source residuals and refusal/audit reproduced; tests above | Remote T1/CI before this document integrates | Local package |
| Financial C-01 resolution | None supplied | Authorised per-row correction/decision | BLOCKED; no bypass |
| Tax grid extra allocations | Only Q44/S44 proven | Assessment-year/type/unit/source bridge | OPEN; no layout gain |
| Windows/offline visual review | Not executed | Suitable Windows environment and acceptance evidence | UNVERIFIED |
