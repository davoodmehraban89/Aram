# Aram — 1404 source workflow

## Authority and boundary

- Repository: `davoodmehraban89/Aram`; target: `source-data-cleanup`.
- Starting integration SHA: `f1018d8a53a30d5b30a89aa4683e24f8a9ab7b4c`.
- This work uses the 1404 mapping workbook and 1404 ledger structure only. Do not infer a 1403 schema.
- Preserve all files under `data/` and `samples/`; never rewrite the uploaded workbook as CSV or v0.2.
- A technical pass is not financial approval. Unresolved rows and unexplained differences remain explicit.

## Five stages

1. **Mapping intake.** Upload the original `mapping_1404.xlsx`, sheet `Data`, before ledger import. Preserve bytes, row numbers, all 18 columns and text formula keys. Preview exact SHA-256, structural/row errors and duplicates. Confirm only against the same year, actor, file, preview ID and idempotency key. Append versions and receipts.
2. **Ledger import and resolution.** Import account total, account, four detail levels and exact rial amounts. Resolve each row against the confirmed mapping version. Show unique, missing and ambiguous matches; preserve source sheet/row and period. Prove coverage against the real 1404 workbook volume.
3. **Partial classification transfer.** Record source, destination, reason and paired entries. The 1,000 → 700 + 300 test must preserve total Source and raw ledger balance. Reject over-transfer, duplicate replay and concurrent over-allocation.
4. **Source export and financial trace.** Export the same 26 columns in the 1404 order. Bind draft notes, BS and IS to the exact Source version. Trace amounts to imported rows and test the normal UI, errors and exported file with Playwright.
5. **Windows Setup.** Build Setup.exe from the accepted SHA. Test fresh install, in-place upgrade and alternate install path on the installed application. Report EXE SHA-256, code SHA, artifact link and Windows evidence.

## Invariants

- Raw ledger balances and source files are immutable; reclassification is a separate, paired overlay.
- Exact integer rial amounts only; no float conversion for accounting values.
- No guessed mapping, zero-fill, silent drop or source mutation. Ambiguity is a visible state.
- Preview is invalidated on file/year change. Confirmation is atomic and replay-safe.
- Company/year isolation, source lineage, version history and recovery are mandatory.
- Every financial output identifies its Source version and source rows. Draft output is not approved output.

## Verification and integration

- Each stage has a focused PR from the live target SHA, rollback notes and tests.
- T1 is a fresh-checkout run on the exact PR head. Required CI must pass on that same SHA.
- Review changed files and only relevant failure logs; do not repeat already-passing suites on the same SHA.
- Squash only after T1 and all required checks pass, then verify the merge SHA and target branch.
- Financial acceptance remains a separate, evidence-based decision. Record missing evidence and unexplained amounts without forcing a match.
- On interruption, record target SHA, PR, last accepted stage, last test result and the first command to resume.
