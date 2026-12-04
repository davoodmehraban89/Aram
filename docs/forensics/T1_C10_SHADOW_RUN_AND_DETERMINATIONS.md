# T1 — C10 Shadow Run evidence & R3/R5 forensic determinations

- Role: **T1** (independent verification — re-derives every figure; never trusts the
  implementation phase's claims).
- Date: 2026-12-04 (UTC).
- Directive: the owner delegated all verification/acceptance checks to T1 and
  authorized self-merge (no owner-check handoffs). This document is the T1 result
  for the remaining verification scope: the C10 Shadow Run, the R3 IS-residue
  determination, and the R5 C-01 determination.
- Method: a full production-path Shadow Run on the **one** company available in
  `data/` (fiscal 1404), plus independent re-derivation of the R3/R5 registries.
  No financial value, mapping rule, tolerance, or second company was invented.

## 1. C10 Shadow Run — single company, full production pipeline

Executed end to end on the real `data/source_ledgers/source_1404.xlsx`
(sha256 `5b4790dce6e9ea169d61c68751bc6fd5dc390012bc14473b0298ba5aac30d044`,
32,062,394 bytes) through the **R4 production schema path** (`initialize_database`
→ `alembic upgrade head` → ensure/require D-07 triggers, ADR-035), not `create_all`.

| Step | Result |
| --- | --- |
| 1. Schema | revision **20261204_09**; 28 D-07 triggers verified |
| 2. Import | **131,280** rows for fiscal 1404; **229** accounts; import_version 1 |
| 3. Map | 21 notes, 239 mapping rules — derived from the source's own note column (data-driven, not code constants) |
| 4. Build | BS v1 + IS v1; 6 unmapped accounts |
| 5. Controls | all 15 run (see §1.1) |
| 6. Approval gate | **BLOCKED** (fail-closed) — see §1.2 |
| 7. Export | JSON (year/company/status/statements/notes/lineage) + XLSX (5,945,265 bytes) |
| 8. Backup | audit chain **valid**; database sha256 `f2900c90ca5afe2d2b4a54f9992c57dcd0d2256ec9f5c1b763cc54cecbb396aa`; 1 source file |
| 9. Verify backup | **valid**; hashes recomputed; audit chain re-checked |
| 10. Restore (R4) | verify → copy → `alembic upgrade head` → trigger check; restored to **20261204_09**, `triggers_ok: true` |
| 11. Official comparison | **BS 16/16 (Δ=0)**, **IS 1/6**, **CF 0/6** — reproduces `docs/discrepancies.json` v2 exactly |

### 1.1 Control results (run_controls + build_control_context, the exact API path)

| Control | Severity | Passed | Ran | Meaning |
| --- | --- | --- | --- | --- |
| C-01 | ERROR | ✗ | ✓ | **6 rows** violate opening+debit−credit−closing=0 (the R5 exceptions) |
| C-02 | ERROR | ✓ | ✓ | trial balance balances: Σdebit=Σcredit, Σbalances=0 |
| C-03 | ERROR | ✗ | ✓ | 26 active accounts lack a valid mapping (auto-map completeness) |
| C-04 | ERROR | ✗ | ✓ | 8 accounts in the unknown queue |
| C-05 | ERROR | ✗ | ✗ | not run: prior-year closing unavailable (single period) |
| C-06 | ERROR | ✗ | ✓ | BS equation under the section-aware auto-map |
| C-07 | ERROR | ✗ | ✓ | 12 notes whose sum ≠ the corresponding statement line |
| C-08 | ERROR | ✗ | ✗ | not run: net profit / retained-earnings change unavailable |
| C-09 | ERROR | ✓ | ✓ | equity rows: opening + changes = closing |
| C-10 | ERROR | ✗ | ✗ | not run: cash flow / BS cash balances unavailable (no explicit cash role) |
| C-11 | ERROR | ✓ | ✓ | account hierarchy intact |
| C-12 | ERROR | ✓ | ✓ | every note mapped; no mapping points to a missing note |
| C-13 | INFO | ✗ | ✗ | not run: official statements not loaded into the control context |
| C-14 | WARN | ✗ | ✗ | not run: prior-year balances unavailable |
| C-15 | WARN | ✗ | ✗ | not run: account natures unavailable |

The unrun ERROR controls (C-05/C-08/C-10) **block approval and say why** — the
fail-closed design (ADR-031): an incomplete control set can never approve a year.
C-03/C-04/C-06/C-07 reflect the simplified data-driven auto-map (6 unmapped
accounts; section assignment), not a defect in the rendered statements — the
section-aware build still reconciles BS 16/16 against the official workbook (§1,
step 11). They are mapping-completeness items for the owner's real mapping pass.

### 1.2 Approval gate

`approve_year` returned **approved=false**, blocking =
`C-01, C-03, C-04, C-05, C-06, C-07, C-08, C-10`; unrun = `C-05, C-08, C-10`.
The refused decision is audited (R2). Fiscal 1404 is **UNAPPROVABLE** until the
owner resolves the C-01 exceptions and completes the mapping/context — exactly the
fail-closed behavior the booklet requires. No tolerance or bypass exists in code.

## 2. R3 determination — IS residue (notes 6/7/8/9/20-3)

T1 independently re-derived the build-vs-official comparison
(`compare_built_statements`) on the real source. The IS deltas reproduce
`docs/discrepancies.json` v2 to the million-rial:

| IS note | built (M) | official (M) | Δ (M) | Determination |
| --- | --- | --- | --- | --- |
| 5 | 243,097,686 | 243,097,686 | 0 | matched |
| 6 | −245,897,446 | −245,897,444 | **−2** | **presentation rounding** in the official workbook (per-category rounded sums vs per-account source aggregation). Not a code defect. |
| 7 | −62,814,142 | −62,814,143 | **+1** | same presentation rounding. Not a code defect. |
| 8 | 431,960 | 1,543,514 | **−1,111,554** | **source note misassignment**: 1,111,554 of other income sits in note 9 in the source; the official's own adjustment column (سودوزيان R14C12) records exactly +1,111,554. Needs an explicit owner reclassification decision. |
| 9 | −9,489,628 | −10,601,182 | **+1,111,554** | the same reclassification as note 8. **Notes 8+9 combined match exactly (−9,057,668)** — proving a pure reclassification, not a missing amount. |
| 20-3 | — | −4,697,329 | missing | **absent from source**: no account carries that value and no row is labelled 20-3. Cannot be produced from this source. Cross-references R5 pair A (§3). |

**Determination (R3):** IS 6/6 is **NOT MET** and is **source-data-blocked, not a
code defect**. The "bugs until proven" investigation concludes:
- Notes 6/7 (Δ −2/+1): official presentation rounding — cannot be "fixed" without
  fabricating values; owner acceptance/waiver of the presentation difference.
- Notes 8/9 (Δ ±1,111,554): a single reclassification the official itself records;
  requires an **explicit owner mapping decision** (move 1,111,554 from note 9 to
  note 8). The agent must not invent it. The combined total already matches.
- Note 20-3 (−4,697,329): absent from the source; owner/data escalation (it is the
  same magnitude as R5 pair A, posted to BS note 13 + retained earnings instead).
- CF 0/6: `build_statements` renders BS+IS only (RENDERED_STATEMENTS); CF/EQ
  rendering is a recorded scope gap, not a defect in the rendered statements.

BS remains **16/16 Δ=0**. No tolerance was added; `docs/discrepancies.json` stays
the authoritative registry.

## 3. R5 determination — C-01 exceptions (six rows, fiscal 1404)

T1 independently re-ran C-01 over all **131,280** rows: exactly **6** violating
rows, reproducing `docs/c01_exceptions.json` (schema `aram-c01-exceptions-1`).
Every violating row has only a CLOSING (statement balance); OPENING/Debit/Credit
are null or zero, so residual = −CLOSING. They form **3 offsetting pairs** whose
net is **0 rial**, but each row individually fails C-01:

| Pair | Rows | Magnitude (rial) | Theme |
| --- | --- | --- | --- |
| A | 121669 / 121670 | 4,697,329,586,452 | tax provision ↔ prior-year P&L (سودوزیان سنواتی) |
| B | 121671 / 121672 | 20,909,528,168,795 | employee benefits ↔ early-retirement obligation provision |
| C | 157241 / 207127 | 10,000,000,000,000 | miscellaneous tax ↔ current-year P&L |

**Determination (R5):** fiscal 1404 is **UNAPPROVABLE**. These are direct-to-closing
adjustments that fail C-01 individually. C-01 stays **ERROR** and blocking; **no
tolerance or bypass is created in code** (booklet 2.1). Resolution is the owner's
accounting authority: either (a) decompose each adjustment into real
OPENING/Debit/Credit movements in the source ledger, or (b) record an explicit,
approved accounting exception with rationale in the registry. Pair A's magnitude
equals official IS note 20-3 (−4,697,329 million rial) but is posted to BS note 13
+ retained earnings — which is exactly why R3's IS 20-3 has no source row (§2).
Values were verified against both the real import and the raw XLSX cells; nothing
was invented or corrected.

## 4. Single-company limitation (C10)

C10 final acceptance requires a real period of **two** companies processed end to
end **plus the owner's signature** (booklet 2 §15; RELEASE_CHECKLIST_v1.0.0.md §4).
The repository contains only **one** company's ledgers (`source_1403.xlsx`,
`source_1404.xlsx` of a single entity; one official statement set per year). A
second company's data **does not exist** in `data/`. This Shadow Run therefore
exercises the **full pipeline on the one available company** and documents the
limitation; the **two-company C10 gate and the owner signature remain open**. No
second company was fabricated.

## 5. Reproducibility

`scripts/uat_real_data.py` is the committed, reproducible C10 Shadow Run tool. It
was aligned to the **R4 production schema path** (alembic upgrade head + trigger
check, replacing the legacy `create_all`) and extended with the **R4 restore**
step, so it now covers the complete pipeline: import → map → build → controls →
approval gate → export → backup → verify → restore. Run:

```bash
python scripts/uat_real_data.py --year 1404 --out /tmp/aram-uat
```

Its auto-map is a simplified gate demonstration; the precise section-aware R3
reconciliation (BS 16/16, IS deltas above) is produced by `compare_built_statements`
on the section-aware mapping, as recorded in `docs/discrepancies.json`.

## 6. Conclusion

- The full production pipeline works end to end on the real 1404 data; the
  approval gate is correctly **fail-closed**; backup/verify/**restore** (R4) pass.
- R3 IS residue and R5 C-01 are **source-data / owner-decision items, not code
  defects**; both registries are independently reproduced; no values or tolerances
  were invented.
- C10 GA is **not** achievable by the agent: it needs a second company's real data
  and the owner's signature. The release-state decision is recorded in **ADR-037**.
