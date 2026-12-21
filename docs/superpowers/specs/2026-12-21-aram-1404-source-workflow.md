# Aram — 1404 source workflow

## Scope and authority
- Target: `davoodmehraban89/Aram:source-data-cleanup`; base `f1018d8a53a30d5b30a89aa4683e24f8a9ab7b4c`.
- Use the original 1404 mapping and ledger structures only; preserve `data/`, `samples/` and all source bytes.
- Technical acceptance is not financial approval. Never guess, zero-fill, silently drop or rewrite a source value.

## Five stages
1. **Mapping intake:** upload exact `mapping_1404.xlsx` / `Data` before ledger import; validate 18 columns and source rows; preview exact hash, row/cell errors and duplicates; confirm the same actor/year/file/preview/request; retain versions and receipts.
2. **Ledger import:** import account total, account, four detail levels and exact rial integers; resolve against one mapping version; show unique, missing and ambiguous matches with physical source rows and period; prove 1404 volume and isolation.
3. **Partial transfer:** paired source/destination overlay with reason and lineage. Test 1,000 → 700 + 300, invariant Source total/raw ledger, over-transfer, replay and concurrency.
4. **Source/export/UI:** export the same 26 columns in 1404 order; bind draft notes, BS and IS to the Source version; amount-level trace; Playwright from empty company through export/open and error paths.
5. **Windows Setup:** build from accepted SHA; test fresh install, in-place upgrade and alternate path on installed app; deliver ZIP/EXE, EXE SHA-256, code SHA, version and Windows evidence.

## Invariants and gates
- Raw ledger and canonical sources are immutable; transfers are a separate paired overlay.
- Exact integer rial arithmetic; no float conversion. Every output names its Source version and source rows.
- Company/year isolation, version history, receipts and recovery are mandatory; previews clear on file/year change.
- Each stage has a focused PR, rollback, fresh T1 and required exact-head CI. Squash only after T1 PASS and CI green; verify merge SHA.
- Report unresolved rows and unexplained differences. Draft output is not approved output.
- On interruption, record target SHA, PR, last accepted stage, last test and first resume command.
