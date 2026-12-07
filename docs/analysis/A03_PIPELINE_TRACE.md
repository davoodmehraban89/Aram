# A03 — Operational comparative pipeline trace

Verified base: `4721ec3e6c3346821f4370f2e68dc10c06874972` (PR #170). **Stage 0 analysis only; A03 implementation remains OPEN.** Work order: [A03](../work-orders/A03_OPERATIONAL_COMPARATIVES.md).

## Actual path, not an inferred capability

| Layer | Existing behavior / source | Missing connection |
|---|---|---|
| Persisted build | `services/statement_build.py::build_statements` writes FinancialStatement/StatementLine per year/version | Multi-period presentation not attached to the operational result |
| Multi-period helper | `services/multi_period.py::build_multi_period` builds two periods, applies explicit RestatementSet and optional PriorStatementImport, returns per-note MR column dictionaries, audits applied entries | No call from statement API or operational export collector; response is not a persisted presentation snapshot |
| Rounding / identity | `note_totals_mr` picks latest statement per type, rounds each line to MR, groups by note_number | Not an exact-rial per-line contract. Cannot join by note IDs across years or reverse MR back into exact rials |
| Web GET | `statement_api.py::list_statements` selects **all versions**, ascending by type/version, serializes current `mapped_total` and target_note_id | No comparative metadata/value/source; no common presentation assembler |
| Web rendering | `StatementView.tsx` uses `.find(type === active)` and one amount column | With multiple versions it picks the first returned version, whereas exports pick latest. This is an additional code-path risk, not independently executed financial evidence |
| Export collector | `services/statement_export.py::collect_export` picks latest per statement type, returns current exact-rial/MR amounts and current lineage | No comparative/restatement/opening columns or per-period lineage |
| JSON | `export_statements_json[_bytes]` consumes collect_export | Same single-period limitation |
| Operational Excel | `export_statements_workbook` consumes collect_export; columns line_order/label/current rial/current MR | Same limitation; exact-rial text preserved |
| Print Excel | `export_statements_word_ready` consumes collect_export; label/current MR | No comparative period headers/amounts |
| Word/PDF | `services/print_render.py::_section_rows` emits label + one mapped_total_million text per statement row | No comparative period headers/amounts; bundled font alone does not prove correct multi-period layout |
| API export routes | `statement_api.py` dispatches the shared collector/renderers for xlsx/json/docx/xlsx-print/pdf | Existing common single-period collector is the integration point, not the formatter or a new frontend arithmetic path |

Search evidence: `rg -n 'build_multi_period|opening_import|RestatementSet' backend/src/aram_backend/statement_api.py backend/src/aram_backend/services/statement_export.py` finds no operational use. Models do not provide a named persisted multi-period presentation entity; domain inputs alone are not a complete real-mode UI workflow.

## Period-basis hazards already visible in code

- `domain/restatement.py::three_column` has legacy and explicit-opening modes. Legacy `prior_opening` is the prior as-reported build; explicit-opening mode means a separate prior-prior opening basis. These cannot receive one undifferentiated UI title.
- In explicit-opening mode, the helper permits a missing prior base to start from zero for documented adjustments. The operational contract must retain source availability separately; it cannot present every missing prior value as a measured zero.
- `domain/prior_statement.py` explicitly labels official opening imports TEST/DEMO. No implicit fixture load or approval bypass is authorised.
- Comparative ledger columns are **not owner-gated**. Existing prior ledgers can supply as-reported data with accurate labels/provenance. Only additional restatement/opening claims need their own documentation; absence of those claims is not a reason to suppress an available prior ledger.

## Ordered implementation decisions

1. Define the shared, backward-compatible operational presentation and stable line identity, with explicit period/basis/unit/availability and source-version/line provenance. Resolve latest versions consistently for web and all exports; constrain comparative year to the same company.
2. Wire actual prior ledger sources and, where supplied, documented restatement/opening inputs. Keep exact rials and presentation MR distinct. Never guess a delta from the official target.
3. Add synthetic service/API integration tests before UI changes: unequal periods, absent prior vs zero, latest version, same-company isolation and opening-basis independence.
4. Wire the frontend and all renderers to that payload in serial compatible PRs, with real user-display tests and per-format value/header checks.
5. Reconcile applicable 1403/1404 outputs; run multi-page Persian/offline review and Windows acceptance where available. Do not claim these platform checks from unit tests.

## Validation of existing paths

`cd backend && pytest tests/test_multi_period.py tests/test_comparative_columns.py tests/test_statement_export.py tests/test_print_render.py -o addopts="" -q`: **46 passed**. These are separate helper/export/render tests, not proof of operational comparative wiring.

## Current acceptance ledger

| Task | Acceptance evidence | Open items | Integration state |
|---|---|---|---|
| A01 exact rial display | 129 frontend tests, fresh-checkout T1, quality/Playwright/Hygiene | Windows visual acceptance not included | MERGED #167, `2fc5c53` |
| A02 export lifecycle | 138 frontend tests; real-transport 500/retry/401/network tests; fresh-checkout T1 and CI | None in A02 implementation scope | MERGED #168, `5e2ec27` |
| A03 comparatives | Code-path trace above; existing helper tests are not end-to-end acceptance | Shared contract, persistence/input wiring, API/UI/all formats and platform review | OPEN; stage 0 only |
| A04 extraction | 86-cell reproducible probe, missing/zero and offsetting-account tests, backend 860 PASS/1 skip; baseline unchanged | Independent account-selection/netting/rounding basis before a pack layout | Analytical audit MERGED #170, `4721ec3`; extraction OPEN |
| A05 independent checks | Six raw-source residuals, temporary-DB refusal/audit and 31 existing tests reproduced | Authorised source decisions + tax assessment-year/type/unit evidence | Technical package MERGED #169, `26e9e8b`; financial resolution BLOCKED |

No matrix increase is claimed by this trace. Windows/offline visual acceptance remains UNVERIFIED, not a software defect disposition.
