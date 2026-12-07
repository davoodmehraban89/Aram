# A03 — Operational comparative pipeline (M0 staged work order)

## Objective / authority
Owner corrective booklet 12.md A03: one governed comparative presentation from build through API, web and all five exports, preserving period/basis/units/sign/provenance and distinguishing missing from zero. B1 and F1 changes in serial compatible PRs; T1 verifies independently.

## Verified starting point
Repository davoodmehraban89/Aram; source-data-cleanup @ 4721ec3e6c3346821f4370f2e68dc10c06874972 (#170 MERGED). Fixed Arena branch arena/094f314c-aram. No open PR collision.

## Stage 0 (this documentation task)
Allowed: this work order; `docs/analysis/A03_PIPELINE_TRACE.md`; `PROJECT_STATUS.md`; append-only `docs/PROJECT_LOG.md`. Trace the actual consumers and define implementation gates. No runtime change or completion claim for A03.

## Serial implementation scopes (separate focused PRs, rebase to verified live base)
1. B1 contract/presentation: backend services (`multi_period.py`, `statement_export.py`, new presentation service if justified), statement API and relevant tests. If persistent comparative/restatement inputs require a schema change, issue a migration-specific scope with round-trip gates before editing migrations/models. Preserve backward-compatible current fields. No new dependency without ADR.
2. F1 consumer: `frontend/src/api/types.ts`, `frontend/src/components/StatementView.tsx` and related tests; consume shared explicit period columns, not client-side recomputation. Preserve A01 precision and A02 download lifecycle.
3. B1 renderers: statement export/print renderer and relevant tests, using the same presentation payload and period metadata; no separate financial logic per format.

## Required accounting/contract properties
- Prior ledger amounts are not owner-gated. Resolve the same company and intended fiscal year deterministically; never another company's year. Display supported as-reported prior data with that basis, not falsely labelled as restated.
- A documented restatement/opening import is additional evidence, not a blanket prerequisite for displaying existing comparative ledger data. Do not auto-load official fixtures into a real year or claim a delta was authorised just because it is zero.
- Period descriptors include fiscal year, basis (as reported/restated/opening), unit and availability/provenance. Each value traces to the appropriate period's statement version/line/source or documented adjustment. Missing periods/notes stay missing, distinct from real zero.
- Use approved pack columns per statement; do not indiscriminately add a balance-sheet opening column to every statement type. Opening and prior closing are not interchangeable.
- A shared presentation assembler must feed web/JSON/Excel/print Excel/Word/PDF. Prevent all-version list vs latest-only export disagreement. Do not infer stable cross-year identity from mutable labels or database IDs alone.
- Preserve exact integer-rial strings; explicit MR conversion follows the applicable presentation policy, never Number round-trip. Existing MR-only multi-period helpers cannot silently provide exact-rial provenance.

## Acceptance / tests
Synthetic distinct current/prior values through build -> API -> UI -> each output, exact signs/units/period titles/provenance. Missing prior, real zero, different company, multiple versions, restated-vs-as-reported and opening independence. Then independently check applicable 1403/1404 cells against sources and record differences. Preserve tested 28/28 current statement parity.

Backend coverage >=80/90, ruff, mypy; migrations SQLite/PostgreSQL if changed. Frontend lint/typecheck/test:coverage/build and production audit. Multi-page Persian PDF/Word/print Excel, bundled font/offline and Windows review must be separately executed or explicitly UNVERIFIED. Fresh-checkout T1 and actual-head required CI before ADR-034 integration. No tag/release/source-value changes.

Rollback each focused commit; any future schema change needs explicit recovery evidence. Stage 0 acceptance is tracing evidence only, not A03 product completion.
