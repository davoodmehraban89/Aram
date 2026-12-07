# A03c — Shared persisted periods in all operational exports

Base source-data-cleanup @ ec8f33662d7a4c41ad24e4410ca860a1557a7abe (#173 MERGED). Fixed Arena branch arena/094f314c-aram. B1 implementation, fresh-checkout T1.

Allowed: statement_presentation.py, statement_export.py, print_render.py under backend/services; backend/tests/test_period_exports.py; this work order; PROJECT_STATUS.md; append-only docs/PROJECT_LOG.md.

Make XLSX/print-XLSX/Word/PDF consume the same A03a persisted period values as JSON/web. Preserve original XLSX current columns, add explicit comparative values/years/basis/status and statement/line provenance. Preserve exact-rial text; MR display only is labelled. Preserve prior-only rows as unmatched, never current zero. Word/PDF retain existing paragraph-style document structure with explicit period labels/values for both periods per statement row, including missing status and persisted-build basis. Legacy single-period payloads still render.

Test real collector -> export formats with distinct signed periods, zero/missing and prior-only values; inspect workbook cells and Word XML, record PDF text commands/font generation. No claim of approved official comparative/restatement/opening completeness, immutable build-source snapshot, Windows visual acceptance or matrix increase. Multi-page/offline font checks must be explicit, not inferred from one header.

Gates: targeted/full backend coverage80/90, ruff/mypy/format, full diff/source-tree checks, fresh checkout repeats and actual-head CI before ADR-034 merge. No source/schema/dependency/tag/release changes; rollback focused commit.
