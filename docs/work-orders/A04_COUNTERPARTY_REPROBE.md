# A04 — Reproduce counterparty selection evidence before a pack rule

## Objective / authority
Owner corrective booklet 12.md A04. Independently reproduce sheet 25/26 comparisons, preserving missing data, periods, units and provenance. A1 analyst first; no B1 engine layout without an established accounting basis.

## Verified starting point
Repository davoodmehraban89/Aram; accepted base source-data-cleanup @ 26e9e8b223fdea47dabb6fe627995be8b03f4a29 (#169 MERGED). Fixed session branch arena/094f314c-aram. Baseline matrix run in separate checkout /tmp/aram-a05-t1, whose tree equals this accepted squash tree: 1009/3485, 1032/5357, statements 28/28; regenerated report has no diff.

## Allowed paths
`tools/audit_counterparty_notes.py`, `backend/tests/test_counterparty_audit.py`, `docs/analysis/COUNTERPARTY_REPROBE_1404.md`, `docs/analysis/NOTE_TABLE_DERIVABILITY.md`, this work order, `PROJECT_STATUS.md`, append-only `docs/PROJECT_LOG.md`.

## Requirements
1. Read both years under source note 12-1 by T2_CODE then AccountId. Raw account totals must be inspectable for every target cell.
2. Compare explicit sum-all/minimum/negative-sum hypotheses; no selection from the official value. Missing group must remain missing even if the target is zero.
3. State exact before/after production result and source provenance separately from analytical candidate results; do not count probes as engine output.
4. If historical residual coordinates cannot be reproduced, correct that claim explicitly; do not force parity through rounding or zero-fill.
5. Publish a layout only with independently justified account selection/netting, missing-data and rounding/subtotal policy. Otherwise leave extraction open with a specific evidence request.

## Tests / gates
`python tools/golden_matrix.py --year 1404` in separate checkout before changes; compare tracked report. Generate probe report twice and cmp; check 86 unique coordinates/years and source hashes independently. Synthetic tests for missing vs zero, mirror cancellation, min vs sum and signed half-up. Full backend coverage gates, ruff, diff check; fresh checkout T1 repeats relevant evidence and actual-head CI before ADR-034 integration.

No source/fixture/matrix denominator/engine change, company constants in general runtime code, new dependencies, tag or release. Rollback focused audit commit only.
