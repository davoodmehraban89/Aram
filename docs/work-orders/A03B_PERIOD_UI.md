# A03b — Consume persisted-period contract in the web statement

Base source-data-cleanup @ e268057c20e69500a78d1a999e4c86a18104cf57 (#172 MERGED). Fixed Arena branch arena/094f314c-aram; F1 then fresh-checkout T1.

Allowed: frontend/src/api/types.ts, frontend/src/components/StatementView.tsx, frontend/src/components/StatementView.test.tsx, this work order, PROJECT_STATUS.md, append-only docs/PROJECT_LOG.md.

Use A03a current/comparative year, basis, status, exact-rial string and persisted source line ID. Do not calculate comparative values, use labels/IDs as cross-year joins, invent restatement/opening or gate available prior data on owner input. Distinguish real zero, missing values and ambiguous identity; show unmatched prior rows without a fake current zero. Show year/unit and persisted-build basis, offer the correct period's existing drilldown. Preserve legacy current-only payload compatibility, A01 BigInt display and A02 export lifecycle.

Test unequal large signed values, current/comparative year headings, missing/zero/ambiguous states, prior source drilldown, prior-only rows and legacy current-only rendering. Gates: npm lint/typecheck/test:coverage/build/prod audit, fresh checkout repeats; actual-head CI including Playwright before ADR-034 integration. No backend/dependency/schema/source/tag/release changes. Excel/print and authorised additional basis-input workflows remain separate A03 scopes. Revert focused commit for rollback.
