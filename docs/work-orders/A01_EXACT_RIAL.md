# A01 — Exact integer rial display (M0 work order)

## Objective
Preserve every digit of API integer-rial strings through Persian display, including values outside IEEE-754 safe integer range. Owner authority: attached corrective booklet `12.md`, A01; implementation role F1, verification T1 executed sequentially.

## Verified starting point
- Repository: davoodmehraban89/Aram
- Base branch: source-data-cleanup
- Required full base SHA: cd8a329bb38ee583ae295b4cbf5dbf3eca5d8880 (PR #166, MERGED verified live).
- Session branch fixed: arena/094f314c-aram. No open PRs at bootstrap.
- Restored files matched every accepted-base blob; mixed reset aligned Git metadata without overwriting files.

## Strict scope
Allowed: `frontend/src/lib/format.ts`, `frontend/src/lib/format.test.ts`, `frontend/src/components/StatementView.test.tsx`, this work order, `PROJECT_STATUS.md`, append-only `docs/PROJECT_LOG.md`.

1. Format signed decimal integer strings with exact arithmetic, never Number conversion. Preserve null/undefined/empty dash and string API contract.
2. Support canonical API integers, signed and leading-zero forms. Pass unsupported non-integer strings through unchanged rather than interpreting fractional, exponent or radix syntax as rials.
3. Inspect all call sites: StatementView mapped_total, MappingPanel closing, DrillDown mapped_total/effective_balance. All are typed string or nullable string; no numeric call site or API change needed.
4. Add exact unit expectations for large positive/negative, zero, empty and ordinary values; an actual StatementView row test must fail on the old formatter.
5. Repair stale current status references to PR #154 and pending Q10g using live GitHub evidence. Preserve prior log history.

## Prohibited actions
No A02 component refactor in this PR, no API/source/dependency/financial workbook changes, no tags/releases. No new branch. Merge only under ADR-034 after fresh-checkout T1 PASS and green required CI on actual head.

## Tests and verification
From frontend: `npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run build`, `npm audit --omit=dev --audit-level=moderate`.
Before implementation, run added formatter and StatementView tests and record failure. Fresh-checkout verification repeats gates, inspects complete diff and protected trees. `git diff --check` required. Rollback: revert focused commit; no data migration.

## Evidence / completion
PR must record base/head SHAs, exact files, test results, CI links, protected-tree hashes and T1 verdict. Worker output is ready for independent verification, not acceptance. No matrix score gain is claimed by a display precision fix.
