# A03a — Shared persisted-period presentation

Base: source-data-cleanup @ b90207f3882ffe2bf8bd0ab3751b4290734f0e21 (#171). Fixed Arena branch arena/094f314c-aram. M0/B1 work order under owner corrective booklet A03; serial T1 verification.

Allowed: new backend/services/statement_presentation.py, statement_export.py, statement_api.py, backend/tests/test_statement_presentation.py, this work order, PROJECT_STATUS.md, append-only PROJECT_LOG.md (archive append-only history if needed to respect 300-line cap).

Objective: operational API and export collector consume the same latest-version current/prior persisted-line presentation. Exact-rial strings, explicit MR display, fiscal-year/company isolation, missing versus zero and per-period statement/line provenance. Backward-compatible existing current fields. Cross-year key is note number + section within statement type, not label/database ID; duplicate/missing identity is explicit, never arbitrary selection. Prior-only lines must be exposed separately, not silently lost.

Basis is persisted_statement, not an unsupported claim of as-reported/restated ledger data: build adjustments can already exist. No fabricated restatement/opening import or implicit fixture. Existing comparative periods are not owner-gated. Read-only assembly, no new versions/mutations on GET. UI and renderer consumers are subsequent serial scopes; A03 remains partial until those are wired.

Gates: synthetic distinct values, missing year/statement/note/value versus zero, same-company, multiple versions, section mismatch, duplicate identity, prior-only records, exact beyond-2^53 integers. Assert list API and collect_export period payload equality. Ruff/mypy, full backend coverage 80/90, diff/source-tree checks; fresh checkout T1 and real-head CI before ADR-034 merge. No source/dependency/schema/tag/release changes. Rollback focused commit only.
