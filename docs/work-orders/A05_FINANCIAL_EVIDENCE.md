# A05 — Source exception decision package (M0 work order)

## Objective / authority
Owner corrective booklet 12.md A05: independently reproduce six C-01 source exceptions, refusal/audit and fixture rejection; state precise financial evidence requests without modifying values or weakening controls. A1 analyst; sequential T1 verification.

## Verified starting point
Repository davoodmehraban89/Aram, base source-data-cleanup @ 5e2ec271d66816a017f954ea35ea3be6a51b8cb3 (#168 MERGED). Fixed Arena branch arena/094f314c-aram. No open PR collision.

## Allowed paths
This work order; `docs/analysis/A05_DECISION_PACKAGE.md`; `PROJECT_STATUS.md`; append-only `docs/PROJECT_LOG.md`. Read-only inspection of source XLSX, registry, approval/fixture tests. No product-code edits in this analysis task.

## Requirements
1. Re-read every 1404 source row, compute opening + debit - credit - closing independently, compare exact six rows and raw values with registry. Preserve null vs zero in evidence.
2. Record Source!T/U/V/X coordinates, values, year, account and each residual; verify source hash.
3. Attempt service approval with the actual six unrepaired rows in an isolated temporary DB; confirm C-01 blocks, Draft remains and audited refusal exists. Run existing real-mode fixture guard tests.
4. Keep note 13 VAT-labelled turnover separate from note 21 summaries; only Q44 and S44 are proven tax-grid closings. Request assessment-year/type allocation with evidence and units; no inferred bridge.
5. Identify financial decision-maker and exact required source correction/documentation. No new waiver/tolerance/bypass.

## Verification / evidence
`cd backend && pytest tests/test_c01_exceptions_r5.py tests/test_approval_gate.py tests/test_official_fixtures.py -o addopts='' -q`; independent read-only XLSX scan and isolated service refusal reproduction; T1 repeat from fresh checkout; source SHA and protected trees; diff check. Docs-only CI on actual PR head required. Merge under ADR-034 only after T1 PASS and CI; no tag/release.

## Completion / rollback
Independent technical work may finish while financial resolution stays BLOCKED. Report both separately. Revert focused documentation commit for rollback; no database/source recovery needed.
