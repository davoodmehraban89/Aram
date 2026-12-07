# A02 — Observable statement download lifecycle (M0 work order)

## Objective
Every statement export handles rejection, shows pending/error state, permits retry and preserves session expiry behavior. Authority: owner corrective booklet 12.md A02. F1 implementation, T1 fresh-checkout verification sequentially.

## Verified starting point
- Repository davoodmehraban89/Aram; base source-data-cleanup @ 2fc5c53784b432dc492c93e69aa2e726681a0246 (PR #167 MERGED).
- Fixed session branch arena/094f314c-aram; A01 integrated before changing StatementView.

## Strict scope
Allowed: `frontend/src/components/StatementView.tsx`, `frontend/src/components/StatementView.test.tsx`, `frontend/src/components/StatementView.download.test.tsx`, this work order, `PROJECT_STATUS.md`, append-only `docs/PROJECT_LOG.md`.

1. Shared async handler for xlsx/json/docx/xlsx-print/pdf, pending feedback, visible accessible errors and finally cleanup. Prevent duplicate downloads and conflicting build while pending.
2. Keep existing authenticated API download transport and 401 clearSession unchanged.
3. Test actual transport from user click: successful download for all formats, deferred pending state, server failure + retry, 401 clears session and notifies subscribers, network failure caught. No unhandled Promise.
4. Preserve all A01 exact-rial regressions and API string contract.

## Prohibitions / rollback
No backend/API/auth/dependency/financial source changes, no parallel component work, no tags/releases. Only ADR-034 merge after T1 PASS and real-head required CI green. Rollback by reverting focused commit.

## Tests and verification
From frontend: npm run lint; npm run typecheck; npm run test:coverage; npm run build; npm audit --omit=dev --audit-level=moderate. Fresh checkout repeats. Inspect full diff, `git diff --check`, protected data/samples trees. Record actual base/head, files, commands, CI URLs and T1 verdict in PR.

Worker completion is ready for independent verification, not acceptance. No matrix gain claimed.
