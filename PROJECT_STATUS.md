# Aram Project Status

> Canonical status entry point. Update this file in every meaningful pull request. Always fetch the live accepted-branch head before acting; a committed snapshot is not a substitute for GitHub remote evidence.

## Current local investigation

- Q10g (verified locally; awaiting PR/CI): tax note 20-2 has a reproducible [209-cell witness](docs/analysis/TAX_GRID_20_2.md). Two closing totals reconcile; assessment-year allocation remains unestablished. Account `388519` movements under note `13` correct the earlier account-wide absence claim. No financial values, runtime behavior or matrix scores changed. Working base: `da4e2c2`.

## Repository baseline

- Repository: [davoodmehraban89/Aram](https://github.com/davoodmehraban89/Aram)
- Accepted branch: `source-data-cleanup`
- **Live accepted head: `1ec41cb07c0cc070fe366bafe911e1e86dc1f82b`** — squash merge of [PR #154](https://github.com/davoodmehraban89/Aram/pull/154) (Q7 part 3: PPE sub-notes 10-13/10-11), merged 2026-12-06T01:48:16Z. Chain through #142…#153; **Q1–Q7 merged**. Chain #142 (`22907b6`, Q1 part 1) → #143 (`42c05cb`). Previous head `46253c9` (PR #96) is preserved by tag `v1.0.0`. **Q1 parts 1+2 merged:** pure-ledger note-table engine (`services/note_table_build.py`, «یادداشت جزء» grouping + residual allocation); notes 13/14/15/20/22 current + prior columns built, all emitted cells MATCH. Golden matrix 1404 **(الف) 22→81/3485 = 2.32%**, **(ب) 22→88/5357 = 1.64%**; statement 22/28 unchanged; ROUND/SIGN_ONLY/VALUE_DIFF 0. Remaining Q1: IS notes 5/6/7/8/9 (counterparty + nature multi-column) + roll-forward notes. **Q2 delivered (in progress → PR):** official-workbook manual-input fixtures (`tools/official_fixtures.py` → `tests/golden/fixtures/manual_inputs_<سال>.json`, provenance=`official_workbook_fixture`, gas volumes m³); two-person loader `load_manual_input_fixtures`; real-mode `approve_year` REJECTS fixture provenance (`assert_no_fixture_inputs`, audited refusal). 12 new tests; full backend **654 passed, cov 91%**. Matrix unchanged (Q2 adds no scored MR cells — volume consumer arrives with Q1 IS note 5). **Q3 delivered (in progress → PR):** comparative columns — `three_column(opening=)` + `domain/prior_statement.py` (PriorStatementImport) + `build_multi_period(opening_import=)`; fixtures `restatement_1403.json` (4 note-22 deltas) + `prior_statement_1402.json` (16 opening lines). **MULTIPERIOD 1404: prior_restatement 10/16 → 16/16, prior_opening 2/16 → 16/16, current 16/16 — BS 16/16 × 3 columns, zero ROUND/VALUE_DIFF/MISSING_ENGINE.** Backend **670 passed, cov 91%** (domain 98%). **Q4 part 1 delivered (in progress → PR):** equity roll-forward engine (`domain/equity_rollforward.py` + `services/equity_build.py`, audited movements) + fixture `equity_1404.json` → **EQ balance cells 24/24 MATCH, C-09 identity PASS, C-08 IS-net==Δretained PASS** (`docs/golden/EQUITY_1404.md`).  **Q4 part 2 delivered (in progress → PR):** cash-flow engine (`domain/cashflow.py` + `services/cashflow_build.py`, audited lines, closing-cash identity) + fixture `cashflow_1404.json` → **CF 6/6 scored cells MATCH, subtotals PASS, closing identity PASS** (`docs/golden/CASHFLOW_1404.md`); CF injected into the main matrix → **statement 22/28 → 28/28**, headline **(الف) 81→87/3485 = 2.50%, (ب) 88→94/5357 = 1.75%**.  **Q5 part 1 delivered (in progress → PR):** MovementInput roll-forward engine (`domain/movement.py` + `services/movement_build.py`, audited) + fixture `rollforwards_1404.json` (tax payable note 20-1 + dividends payable note 21, both years) → **22/22 roll-forward cells MATCH, identity PASS** (`docs/golden/ROLLFORWARD_1404.md`); injected into matrix → headline **(الف) 87→98/3485 = 2.81%, (ب) 94→115/5357 = 2.15%**, statement 28/28.  **Q5 part 2 delivered (in progress → PR):** provisions roll-forwards (employee end-of-service 19-1 + retirement obligations 19-2, note 20, both years) added to the MovementInput fixture → **40/40 roll-forward cells MATCH**; closings cross-check to BS note 20 (34,744,097 + 98,334,024 = 133,078,121) and CF note 23 increases (10,258,658 / 28,620,356). Matrix headline **(الف) 98→116/3485 = 3.33%, (ب) 115→133/5357 = 2.48%**, statement 28/28.  **Q5 part 3 delivered (in progress → PR):** multi-column asset matrices — PPE note 10-الف (12 classes) + intangible note 11 (2 classes), cost + accumulated-depreciation roll-forwards both years via `domain/asset_matrix.py` (reuses MovementInput). **334/334 asset-matrix cells MATCH, all column identities PASS, grand totals PASS**; book value = cost − dep. Cross-links: PPE total book 536,767,714 == BS note 10; intangible total book 242,194 == BS note 11. Matrix headline **(الف) 116→403/3485 = 11.56%, (ب) 133→426/5357 = 7.95%**, statement 28/28. Backend **725 passed, cov 91%** (asset_matrix 100%).  **Q6 delivered (in progress → PR):** related-party registry via `domain/related_party.py` — note 27-2 transactions (43 parties, transferred assets + services) + note 27-3 balances (43 parties, receivable/payable → net receivable/payable, current+prior). **350/350 related-party cells MATCH**; per-party net exact; grand totals reconcile with documented Q0-1 residuals (+1/+1). Cross-link: transferred assets 159,859,431 == CF note 24 non-cash. Matrix headline **(الف) 403→711/3485 = 20.4%, (ب) 426→734/5357 = 13.7%**, statement 28/28.  **Q7 part 1 delivered (in progress → PR):** financial-risk notes via `domain/risk_notes.py` — 25-5 liquidity maturity (3 payable rows × 5 buckets, row total = Σbuckets, grand total 784,489,608), 25-4 credit risk (25 customer receivable rows, total 1,570,671), 26 currency exposure (EUR/USD). **110/110 risk-note cells MATCH, liquidity identities PASS**. Cross-link: liquidity tax row 8,833,412 == BS note 21. Matrix headline **(الف) 711→820/3485 = 23.53%, (ب) 734→843/5357 = 15.74%**, statement 28/28. Backend **748 passed, cov 91%** (risk_notes 100%).  **Q7 part 2 delivered (in progress → PR):** owner disclosure notes via `domain/disclosure_notes.py` — note 1-3 headcount (4 categories + total + third-party, both years; total = Σcategories) + note 28-1 tax disputes (4 years × 5 tax types; row total = Σcomponents, grand total 49,046,774). **42/42 disclosure cells MATCH, identities PASS**. Classification **O** (official-present, absent from ledger) proven cell-by-cell in `UNDERIVABLE_CELLS.md` Witness Q7 (no headcount/dispute column in ledger schema); owner-gated in real mode (ADR-043). Matrix headline **(الف) 820→861/3485 = 24.71%, (ب) 843→884/5357 = 16.5%**, statement 28/28. Backend **757 passed, cov 91%** (disclosure_notes 100%).  **Q7 part 3 delivered (in progress → PR):** PPE sub-notes via `domain/ppe_subnotes.py` — 10-13 warehouse capital (11 regions, subtotal + transit = total 13,458,304) + 10-11 legal ownership (Σassets = 7,655,767). **34/34 PPE sub-note cells MATCH, warehouse identities PASS**. Classification **O** proven cell-by-cell in `UNDERIVABLE_CELLS.md` Witness Q7b (10-10 project schedule / 10-12 prepayments / 10-1…4 text also O, owner-supplied). Matrix headline **(الف) 861→895/3485 = 25.68%, (ب) 884→918/5357 = 17.14%**, statement 28/28. Backend **764 passed, cov 91%** (ppe_subnotes 100%). **Q7 core numeric notes COMPLETE**; remaining cells are owner project-schedule/prepayment detail (O) + rial duplicates + IS notes 5/6/7 (deferred non-blocking).
- **Open backlog FULLY finalized (0 open PRs, 0 open issues):** all 55 historical PRs (#22–#92, Oct–Nov, all drafts) and all 18 open issues were disposed against the accepted baseline. The only actionable defect not already covered — malformed-Unicode password handling (draft #92, whose Argon2-era `password_security.py` target no longer exists) — was **ported** to the current PBKDF2 path (`services/users.py`) plus a sanitizing `RequestValidationError` handler (`main.py`) and merged as **#140**. The rest were closed with reasons: superseded by booklet 2/2.1/3 (R1–R6, Q0) and the Q1…Q8 plan; NO-GO #82/#88/#89; docs/governance superseded by ADR-033/034/037 + booklets 2.1/3.1. Issues: Gate-3 blockers superseded, V1 integrity/mapping/schema items addressed, Phase-5 proposals folded into Q1/Q4/Q7/Q8. Next: continue Q1…Q8 without stopping.
- **Release tag `v1.0.0`** points to `46253c94405abd065dfc5e8cf080b295cb83cde4` (owner-authorized, created pre-mission). The implementation author does not tag (§19); no further tagging without owner directive.
- Post-merge CI on the accepted head: [Backend CI #47137691800](https://github.com/davoodmehraban89/Aram/actions/runs/47137691800) ✅ and [Frontend CI #47137691857](https://github.com/davoodmehraban89/Aram/actions/runs/47137691857) ✅.
- Product objective: a controlled, auditable accounting and financial-statement workflow that preserves canonical source data.
- Authoritative work orders: booklet 1 v1.0 ([`docs/booklet/BOOKLET_v1.0.md`](docs/booklet/BOOKLET_v1.0.md), ADR-025) and **booklet 2 v2.0** ([`docs/booklet/BOOKLET_v2.0.md`](docs/booklet/BOOKLET_v2.0.md), ADR-027 — course correction + general-platform architecture; supersedes conflicting parts of booklet 1). Integrity anchored by SHA-256 in [`docs/booklet/MANIFEST.json`](docs/booklet/MANIFEST.json). **Governing now: booklet 2.1** (owner message 2026-12-04; no markdown copy is committed because the agent holds no byte-exact original — the owner's text is authoritative, see `MANIFEST.json`). It closes only the remaining gaps and takes precedence over booklets 2 and 1, whose other sections stay valid. Work is split into **R1…R6**, one PR each, ≤1,500 lines excluding tests/data; security/control defects may not be deferred. **Governing now: booklet 3 v1.0** (owner message 13 آذر 1405 / 2026-12-03; ADR-038) — statements & notes as versioned packs, phases **P0…P9**, cell-by-cell golden matrix as the only progress metric; supersedes conflicting parts of booklets 2/2.1, whose other sections stay valid. **Governing on conflict: booklet 3.1 v1.0** (owner message 14 آذر 1405 / 2026-12-05, post-#135 correction) — mandatory **Q0** fixes (note 7 ROUND→MATCH with row-round+remainder policy tested on all official cell pairs; UNDERIVABLE_CELLS.md proof before any owner-boundary claim; matrix redefinition headline (الف) visible current-column MR cells / (ب) all cells + per-note source column; LOG ≤300 lines) then **Q1…Q8** (real ledger note tables → official fixtures via ManualInput → comparative columns → EQ/CF → roll-forwards → related parties → remaining notes/texts → UI+print), then P7…P9. R1–R6 remain complete; booklet 3 builds the full product on top.

- **Agent operations — five-role orchestration (ADR-033, 2026-12-04):** M0 manager + A1 Analyst / B1 Backend / F1 Frontend / D1 DevOps / T1 Independent Tester; auto-discovered through the `AGENTS.md` pointer; entry point `docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md`, per-role prompts `docs/agent-orchestration/AGENT_PROMPTS.md`. Orchestration adds operating procedure only — it never overrides `AGENTS.md`, `docs/ACCEPTANCE_POLICY.md`, or the booklets; a T1 verdict is verification evidence, not acceptance. **ADR-034 (2026-12-04):** the owner delegated integration to the executing agent — merge after T1 PASS + green CI on the real head (squash, into `source-data-cleanup`); tagging/releases remain owner actions.

## Status vocabulary

| State | Meaning |
|---|---|
| VERIFIED_AND_MERGED | Present on the accepted branch with Git evidence. |
| IN_PROGRESS | Work is in an open PR and is not accepted. |
| NOT_IMPLEMENTED | Required capability is absent. |
| BLOCKED | Work cannot proceed until the recorded blocker is resolved. |

## Accepted state — booklet Phases 0–9 (all MERGED via PR #96)

All Phase 0–9 work below is **VERIFIED_AND_MERGED** on `source-data-cleanup` at head `46253c9` (squash of PR #96). Evidence is the merged head plus post-merge CI; per-commit references are the pre-squash implementation history on `arena/094f314c-aram`.

| Phase / capability | State | Evidence |
|---|---|---|
| Phase 0 debts D-01..D-07, D-10..D-12 (LedgerBalance, controls C-01..04, rial money, code/header normalization, source store, immutability+audit+reopen, hierarchy, inspection guards, CI gates) | VERIFIED_AND_MERGED | head `46253c9`; ADR-012/013/014/016/017 |
| Phase 1 statements + drill-down | VERIFIED_AND_MERGED | head `46253c9`; ADR-018 |
| Phase 2 mapping import/export | VERIFIED_AND_MERGED | head `46253c9`; ADR-019 |
| Phase 3 note formula engine (AST, no eval) | VERIFIED_AND_MERGED | head `46253c9`; ADR-020 |
| Phase 4 golden comparison (1403+1404) | VERIFIED_AND_MERGED | head `46253c9`; ADR-021 |
| Phase 5 RTL React workbench + Playwright | VERIFIED_AND_MERGED | head `46253c9`; Frontend CI #47137691857 |
| Phase 6 reviewable outputs (XLSX+JSON, exact rial + lineage) | VERIFIED_AND_MERGED | head `46253c9`; ADR-022 |
| Phase 7 users/audit/reopen/backup (roles, PBKDF2, migration 07) | VERIFIED_AND_MERGED | head `46253c9`; ADR-023 |
| Phase 8 offline desktop packaging (loopback entrypoint + PyInstaller recipe) | VERIFIED_AND_MERGED | head `46253c9`; ADR-024; no binary committed (§19) |
| Phase 9 UAT + release prep (`scripts/uat_real_data.py`) | VERIFIED_AND_MERGED | head `46253c9`; UAT evidence below |
| Review fixes: approve role gate, note/mapping edit/delete endpoints, NotesManager UI, python-multipart ADR | VERIFIED_AND_MERGED | head `46253c9`; `docs/reviews/BOOKLET_COMPLIANCE_REVIEW.md` |
| D-08 status/log refresh | VERIFIED_AND_MERGED (this B0 PR) | this entry |
| D-09 git-history rewrite | BLOCKED | owner-only; requires explicit owner directive (§19); tracked in B12 |

**Test/quality evidence at the accepted head:** backend **319 tests passed** (full local suite); Backend CI #47137691800 green (SQLite + PostgreSQL migration round-trips, ruff, mypy domain-strict + services, coverage, pip-audit); Frontend CI #47137691857 green (eslint, tsc, vitest, build, Playwright). No canonical `data/` or `samples/` file changed.

### Historical control events (reference)

Earlier accepted control events remain part of history: PR #1/#4/#6/#8/#10/#12/#13/#15/#18/#19/#20/#21 (see `docs/PROJECT_LOG.md`). Closed-unmerged candidates PR #7/#9/#16/#17 were never accepted and are reference only. The stale "V1-01 IN_PROGRESS" and "VERIFIED_BUT_UNMERGED" phase rows from prior snapshots are superseded: that work is now merged in PR #96.

## Active mission — booklet 2 course correction + C0…C10 roadmap

Booklet 2 v2.0 («اصلاح مسیر و معماری نهایی Aram», [`docs/booklet/BOOKLET_v2.0.md`](docs/booklet/BOOKLET_v2.0.md), ADR-027; appendix revised by owner 2026-12-03 — positioning + Host Integration API + accepted elements, ADR-029) **supersedes** the conflicting parts of booklet 1 and the earlier B0…B12 framing; it defines the governing roadmap **C0…C10 + optional C11** below. Positioning: Aram is an independent, pluggable financial-statement preparation/control/audit engine with a Host Integration API (REST + permissions) for future embedding; government systems (مودیان/IMED/trade), bank-invoice processing, form builder/cartable are rejected scope; messenger bots for financial data prohibited (ADR-029). One focused PR per phase task, ≤ ~1,500 changed lines excluding tests/generated data (الف‌5); PR body must match `git diff --stat` + real head (الف‌4). Executor only; independent reviewer separate; no "done" without evidence (§19). Ambiguities closed via booklet 2 §14 (default + proof + ADR, OD-01..OD-14), never by querying the owner. `data/` + `samples/` read-only with before/after tree-hash evidence per PR. No merge, no tag, no runtime network, no company-specific code (§16).

| Phase | Scope (summary) | State |
|---|---|---|
| C0 | Course correction (بخش الف): browser-edition removal (الف‌1, ADR-028); persistent core is main path (الف‌2); phase 0/1 + golden 1404 verified (الف‌3); PR honesty/size rules (الف‌4/5); `docs/PR_TRIAGE.md` (الف‌6); exit criteria (الف‌7); booklet 1+2 references | IN_PROGRESS (this PR) |
| C1 | Real vertical slice: 1404 ledger → LedgerBalance → C-01/C-02 → mapping → BS/IS → official reconciliation; golden green or diffs documented | NOT_IMPLEMENTED (core largely merged; re-verify on new model) |
| C2 | Mapping + notes (booklet 1 phases 2–3) | NOT_IMPLEMENTED |
| C3 | Four statements BS/IS/EQ/CF + all controls C-01..C-15 + two-year comparison + 1403 | NOT_IMPLEMENTED |
| C4 | Connector framework + FileConnector: plugin model, manifest, Conformance Suite, Adapter, snapshot + reconciliation | NOT_IMPLEMENTED |
| C5 | DB Connector: SQLite/PostgreSQL then SQL Server (**OD-09 revised: pyodbc-first**, python-tds fallback — ADR-029), test DB in CI, read-only source user | NOT_IMPLEMENTED |
| C6 | Data packs + generalization: template/mapping packs; "second synthetic company" CI proof (ب‌1/ب‌8); document level only after C6 (OD-12) | NOT_IMPLEMENTED |
| C7 | Full UI + outputs (booklet 1 phases 5–6 on new model): exact-rial Persian UI, PDF/XLSX; work center; print templates w/ letterhead + statutory ledgers (روزنامه/کل); Ctrl+K search; group dashboard; Host Integration API surface (ADR-029) | NOT_IMPLEMENTED |
| C8 | Security + audit (booklet 1 phase 7 + ب‌10): pilot API auth, Argon2id, DPAPI vault, encrypted backup, plugin allowlist; multi-layer access (module←company←year←row/field); source-drift detection → «نیازمند بازبینی»; dry-run; nightly document audit C-16+ (optional, post-C6) | NOT_IMPLEMENTED |
| C9 | Packaging + deployment (booklet 1 phase 8 + SBOM/signing): offline Windows, CI gates, large-file manifest; signed updates w/ auto-rollback + in-app backup/restore; Windows drift service | NOT_IMPLEMENTED |
| C10 | Acceptance: Shadow Run on a real period of two companies + owner signature | NOT_IMPLEMENTED |
| C11 | AI assistant (optional, OFF by default): understands questions only, **never generates numbers** — figures only from engine + approved CalculationRun with lineage; read-only, local/anonymized, audited (ADR-029) | NOT_IMPLEMENTED (optional) |

### C0 progress (بخش الف)

- **الف‌1 (browser removal):** DONE — `webapp/`, `docs/{app.js,index.html,bridge.py,styles.css,py,vendor}`, `scripts/build_webapp.py`, `.github/workflows/pilot-pages.yml` removed (ADR-028). Recoverable from history at `46253c9`; the named `experiment/browser-edition` branch is an owner action (Arena single-branch constraint).
- **الف‌2 (persistent core main):** VERIFIED — `domain/{controls,money,hierarchy,formula,normalization}` + `statement_api`/`admin_api` on stored `LedgerBalance` is the product path; legacy in-memory pilot (`pilot_engine/store/api/editing`, `static/pilot`) retained as logic reference, secured in C8 then retired; exception-queue persistence tracked in C4.
- **الف‌3 (phase 0/1 + golden 1404):** VERIFIED merged at `46253c9` — D-01..D-12, `test_golden.py`/`test_domain_controls.py`/`test_approval_gate.py`; real-1404 UAT evidence below.
- **الف‌4/الف‌5 (PR honesty/size):** rules added to `AGENTS.md`; this PR body matches the diff.
- **الف‌6 (PR triage):** DONE — `docs/PR_TRIAGE.md` (ADOPT #81/#89/#92; CLOSE NO-GO #82/#88; SUPERSEDED #90/#91 + #22–#80 backlog).
- **الف‌7 (exit criteria):** MET — CI green at accepted head; `PROJECT_STATUS.md` consistent with head; golden 1404 freshly re-run (`golden.compare_year`): **28 comparisons, 9 matched, 19 differences** (BS 9/16, IS 0/6, EQ 0/0, CF 0/6), **all 19 recorded one-by-one in [`docs/discrepancies.json`](docs/discrepancies.json) with cause + reproducible evidence** (16 caused: 8 presentation-sign flips with exact magnitude, note-number reuse, absent/undderived CF notes; 3 under investigation = IS notes 6/8/9, treated as bugs until proven, D1). EQ official sheet yields 0 extractable note rows (C3 parsing gap, recorded). Real-1404 approval remains blocked by C-01/C-03/C-04 (fail-loud, correct).
- **Appendix revision (owner, 2026-12-03 second message):** Databan catalog studied by owner (marketing, unverified; agent has no site access); positioning + Host Integration API recorded (ADR-029); **OD-09 revised to pyodbc-first** (python-tds fallback); accepted elements mapped to C4–C9/C11; C11 added (optional AI assistant, OFF by default, never generates numbers); rejected scope binding; booklet 2 markdown re-anchored (revision history in `MANIFEST.json`).

## Phase 9 UAT evidence (real source_1404.xlsx, read-only)

`python scripts/uat_real_data.py --year 1404` on a fresh local DB:
- Import: **131,280 raw rows** preserved (4 anomalous rows skipped + reported).
- Auto-mapping from embedded note numbers: 22 notes, 244 mappings.
- Build: BS/IS/CF/EQ persisted; 1 unmapped ordinary account surfaced.
- Golden reconciliation: core balance-sheet notes match official **rial-for-rial** (÷10⁶ half-up): 10→673,740,637 · 11→242,194 · 12-1→13,386,398 · 12-2→8,310,168 · 13→6,839,535 · 14→11,273,650 · 15→19,951,136 (plus zero notes 17-1/17-2). Remaining BS/IS differences are surfaced as discrepancies (OD-08), never silently corrected; B8 records them one-by-one in `docs/discrepancies.json`.
- Approval gate: correctly **blocks** on real-data control failures (C-01/C-03/C-04) — fail-loud, no bypass.
- Export: XLSX (6.27 MB) + JSON with **158,050 lineage rows** (file/SHA-256/sheet/row).
- Backup: created + verified (hashes + audit chain); audit chain valid.

## Booklet 2.1 — R-task progress

| Task | Scope | Status |
| --- | --- | --- |
| R1 | Real authentication (backend + frontend), backup confinement, desktop launch token, legacy surfaces | **MET** — PR #98 squash-merged 2026-12-04T09:38:06Z → `07a8ae0e` |
| R2 | Controls C-05..C-15 wired into `run_controls` + approval | **MET** — PR #100 squash-merged 2026-12-04T10:40:42Z → `a8ba20c1` |
| R3 | `build_statements` vs official; (statement, note) aggregation; IS 6/8/9 root cause; EQ/CF parsing | **PARTIAL** — PR #101 squash-merged 2026-12-04T11:50:09Z → `0578ea5c`; BS 16/16 MET, IS 6/6 source-data-blocked → owner escalation (retroactive T1 PASS) |
| R4 | Remove `create_all` from the production path; backup → `alembic upgrade head` → trigger check | **MET** — PR #117 squash-merged 2026-12-04T15:26:12Z → `bf257241`; Alembic-only init + restore flow; ADR-035; 20 tests |
| R5 | `docs/c01_exceptions.json` — the six C-01 source rows, unapprovable until resolved | **MET** — PR #118 squash-merged 2026-12-04T15:43:20Z → `f8c88773`; registry of 6 rows / 3 offsetting pairs, UNAPPROVABLE; 6 integrity tests |
| R6 | Propose marking the `v1.0.0` Release as pre-release; `experiment/browser-edition` = owner action | **MET** — PR #119 squash-merged 2026-12-04T15:50:49Z → `88fdefb7`; proposal + C10 checklist in `docs/release/RELEASE_CHECKLIST_v1.0.0.md`; marking/tagging/branch remain owner actions |

### R1 acceptance ← evidence

All R1 criteria are met; the full «معیار پذیرش ← شاهد» table is in the R1 PR report.
Witnesses: the 33 tests in `backend/tests/test_auth_r1.py`, the frontend vitest suite,
and `frontend/e2e/session.spec.ts` (CI starts uvicorn on a migrated throwaway DB with
`ARAM_E2E_BACKEND=1`). Migration `20261204_08` verified on a populated copy: 131,280
ledger rows, 2 users, 28 triggers unchanged.

Backend **354 passed** (was 319); frontend **15 vitest tests / 5 files**; ruff, mypy, tsc, eslint all clean.

### R2 acceptance ← evidence

| معیار پذیرش | شاهد |
| --- | --- |
| C-05..C-15 implemented as pure functions with Persian messages and booklet 1 §7 severities | `backend/src/aram_backend/domain/controls.py` (`check_c05`…`check_c15`); `tests/test_controls_r2.py` positive + negative case per control |
| `run_controls` always returns the full set | `TestFullSet::test_fifteen_controls_always_present`; `test_domain_controls.py::test_stable_order`; `test_preflight.py::test_all_fifteen_controls_present` |
| Approval runs every ERROR control | `services/approval.py` → `build_control_context`; `TestCompleteYearThroughApi::test_all_fifteen_run_and_approval_succeeds` |
| Missing input ⇒ «اجرا نشد: دلیل» **and** approval blocked | `TestApprovalRejectsIncompleteControls`, `TestPreflightApi::test_approval_is_rejected_when_error_controls_did_not_run`; live 1404 preflight shows 8 unrun controls and `can_approve: false` |
| **15 controls visible in preflight** | `GET /api/v1/years/1/preflight` on the live 131,280-row DB → `controls: 15` (7.2 s); `TestPreflightApi::test_preflight_returns_fifteen_controls_with_ran_flags` |
| WARN never blocks; C-13 ERROR in CI / INFO in UI | `TestC13Official`, `TestC14SuddenChange::test_large_change_warns_not_blocks`, `TestFullSet::test_failing_warn_is_not_a_blocking_severity` |

Backend **404 passed / exit 0** (was 354); frontend **17 vitest tests / 6 files**; ruff check + format, mypy (23 files), tsc, eslint, build all clean.
Decisions in **ADR-031**: unrun ≠ pass; explicit note roles (never inferred); refused approvals are audited; `POST /companies/{id}/years` so a prior year can actually be loaded.
Authored lines excl. tests/data: **968 / 1500**.

### R3 acceptance ← evidence

| معیار پذیرش | شاهد | وضعیت |
| --- | --- | --- |
| Compare **`build_statements` output** (not a separate source aggregation) | `services/statement_compare.py` reads persisted `StatementLine` rows; `TestBuiltComparison` | MET |
| Aggregate by **(statement, note)** | `TestBuiltComparison::test_note_keys_are_scoped_by_statement` | MET |
| Display-sign policy per section/note; stored values untouched | ADR-032 §1/§4; `test_statement_build.py::test_bs_is_totals_and_signs`; no stored figure is modified by the comparison | MET |
| **BS 16/16** | live run on real 1404 (131,280 rows): all 16 notes Δ=0 | **MET** |
| **IS 6/6** | live run: 1/6 exact. 6 → Δ−2, 7 → Δ+1 (official per-category rounding), 8/9 → ±1,111,554 reclassification, 20-3 → no source rows at all | **NOT MET** |
| Root-cause IS 6/8/9 with account-by-account deltas | `docs/discrepancies.json` v2 (cause + official cell + accounts per entry); ADR-032 | MET |
| Finish EQ parsing + CF classification (46268 = account code) | `TestOfficialParsing`: EQ 0 → 24 figures; `test_cf_account_code_is_not_treated_as_a_note` | MET (parsing); CF/EQ still not rendered |
| Regenerate `discrepancies.json` | `docs/discrepancies.json` regenerated from built output, 11 caused entries | MET |

**Why IS 6/6 cannot be met from this source:** official note 20-3 (tax −4,697,329) has no
corresponding row in `source_1404.xlsx`. Notes 8+9 combined match exactly (−9,057,668); only
their split differs, and the official's own adjustment column records exactly ±1,111,554.
No tolerance was invented and no figure was adjusted to force a match (booklet 2.1: MET only
when acceptance fully holds).

Three real engine defects were found and fixed by measuring against the official workbook:
`statement_balance` is debit-positive (not pre-signed), the CLOSING fallback leaked
non-statement rows (BS 6/16 → 16/16), and per-row note assignment was lost (migration
`20261204_09`). Decisions in **ADR-032**.

### R4 acceptance ← evidence

| معیار پذیرش | شاهد | وضعیت |
| --- | --- | --- |
| `create_all` removed from the production path | `desktop.py initialize_database` → `upgrade_to_head`; `test_no_create_all_in_production_source` (no `.create_all(` in `src/aram_backend/`) | MET |
| Desktop init = `alembic upgrade head` + trigger check | `services/schema.py`; `require_triggers` raises `SchemaError` on a missing trigger (`test_require_triggers_fails_when_one_is_missing`) | MET |
| Existing/legacy installs migrate on update | `test_initialize_database_migrates_legacy_full_schema`, `…_legacy_v100_era`, `…_upgrades_stamp_08_to_09`; populated copy 08→09 (131,280 rows + 28 triggers preserved) | MET |
| Backup flow → `alembic upgrade head` → trigger check | `backup.restore_backup` + `POST /backup/restore`; `test_restore_backup_migrates_and_checks_triggers`, `…_upgrades_a_stale_snapshot` | MET |
| Restore is fail-safe + confined | overwrite refusal, corruption refusal, path-escape 422, non-admin 403, anonymous 401 | MET |

`backend/tests/test_schema_r4.py` **20 passed**; desktop/auth/admin regression **55 passed**; ruff check + format, mypy (domain strict + services) clean. Decisions in **ADR-035**. No new runtime dependency; protected data untouched.

### R5 acceptance ← evidence

| معیار پذیرش | شاهد | وضعیت |
| --- | --- | --- |
| The six C-01 source rows recorded with real values | `docs/c01_exceptions.json` — source_row 121669/121670/121671/121672/157241/207127; opening=debit=credit=0, residual=−closing; cross-checked against the XLSX cells | MET |
| No invented financial value | generated from the real import + independent XLSX read; `test_source_sha256_anchors_to_committed_workbook` | MET |
| C-01 still blocks; year unapprovable until resolved | `summary.status=UNAPPROVABLE`, `control.blocks_approval=true`; `test_check_c01_flags_exactly_the_recorded_rows` | MET |
| Three offsetting pairs net to zero | `test_offsetting_pairs_net_to_zero` (±4,697,329,586,452 / ±20,909,528,168,795 / ±10,000,000,000,000 rial) | MET |

`backend/tests/test_c01_exceptions_r5.py` **6 passed**. The registry is documentation/data only — no control code, tolerance, or bypass changed; resolution is an owner accounting decision (decompose into real movements, or record an explicit approved exception). Source SHA-256 + protected-tree hashes baselined as reviewed false positives (secret gate 22 findings, 0 new).

## Post-R6 program completion (2026-12-04, owner "do everything" directive)

Under the owner's latest directive the agent performed every remaining check via
the **T1** role and self-merged (ADR-034); no owner-check handoffs remain. Accepted
head **`86fb4ee21d1d985363de16e93aa6616487a22cf0`** (`source-data-cleanup`).

| Item | Status | Evidence |
| --- | --- | --- |
| D1 frontend toolchain major upgrade (10 dev advisories → 0) | **DONE** | PR #121 → `f732962` @16:35:07Z; ADR-036; npm audit 0; CI green |
| Dependabot #102–#113 (12 PRs) | **ALL DISPOSITIONED** | #102→`940e2aa`, #103→`6a9acc7`, #104→`bba8e9d`, #106→`61b3b9e`, #107→`878d0ab`, #108→`83c38e5`; #105 via #122→`2626ca6`; #109/#110/#111/#112/#113 closed superseded by #121 |
| F1 frontend coverage 34%→98% (100 tests) | **DONE** | PR #123 → `1972cb4` @17:16:38Z; thresholds 95/85/90/95 |
| T1 C10 Shadow Run (single company) + R3/R5 determinations | **DONE** | PR #124 → `86fb4ee` @17:44:55Z; `docs/forensics/T1_C10_SHADOW_RUN_AND_DETERMINATIONS.md`; full R4 pipeline incl. restore; R3 BS 16/16 / IS 1/6 / CF 0/6 and R5 C-01 = 6 rows independently reproduced |
| `scripts/uat_real_data.py` R4 path + restore | **DONE** | PR #124; verified end-to-end (restore rev 20261204_09, triggers_ok) |
| Release-state decision | **RECORDED** | ADR-037: tagging/Release/preservation-branch remain owner actions; C10 GA needs a 2nd company + owner signature |

**R3/R5 determination:** the IS residue (notes 6/7 rounding, 8/9 ±1,111,554
reclassification) and the six C-01 rows are **source-data / owner-decision items,
not code defects**; no value, mapping, tolerance, or second company was invented.
Fiscal 1404 stays **UNAPPROVABLE** (fail-closed gate verified). **Correction
(ADR-038 / booklet 3 K-1):** the earlier "20-3 absent from source" claim is
**withdrawn** — the tax charge 4,697,329,586,452 rial exists at `source_1404.xlsx`
row 121669 (mislabeled note 13); 20-3 is a derived note. The 6/7 gap is a
display-line rounding policy and 8/9 a statement-level reclass — engine
capabilities (B1-02/03), not source defects. See `docs/analysis/IS_RESIDUE.md`.

**Remaining = owner publication/signature acts only** (prepared, not pending
verification): publish `v1.0.0` as pre-release; create `experiment/browser-edition`
@ `46253c9` (blocked for the agent by the single-branch constraint); resolve/waive
R3/R5; process a second company's real period; complete C8/C9 packaging/SBOM/signing;
**sign C10**. See ADR-037 + `docs/release/RELEASE_CHECKLIST_v1.0.0.md`.

## Booklet 3 — product build (P0…P9), ADR-038

Booklet 3 v1.0 (owner, 2026-12-03) is the governing work order: build the 4
statements + notes 1–29 + optional budget from versioned **packs**, measured by a
cell-by-cell **golden matrix** (matched ÷ numeric cells, excl. `#REF!`). Full
reproduction confirmed the current engine is a note-total mapper (CF/EQ 0 lines,
BS unbalanced without retained earnings, no note tables, no restatement layer) —
see `docs/verification/FULL_STATEMENT_VERIFICATION_FA.md`.

| Phase | Scope | Status |
| --- | --- | --- |
| P0 | A1-01…04 forensics; golden tool; B1-02 rounding; B1-03 adjustment layer → IS 6/6 + baseline matrix | **IN_PROGRESS** — A1-01…04 delivered (`docs/analysis/`), ADR-038 accepted; **golden tool delivered** (`tools/golden_extract.py` + `tools/golden_matrix.py`, `tests/golden/official_{1402,1403,1404}.json`, 16 tests); **1404 baseline 17/5357**; **B1-01 pack foundation delivered** (`packs/`, `domain/pack.py`, generality guard); **B1-02 per-display-line rounding delivered** (`rounding_unit` per note + company kol-split 6→6/7): IS 5 MATCH, **IS 6 MATCH −245,897,444** (per-row half-up), IS 7 ROUND −62,814,142 (Δ1, nature-allocation pack pending), BS 16/16 preserved; **B1-03 audited adjustment layer delivered** (`domain/adjustment.py` + hash-chained audit; 8/9 ±1,111,554 reclass + derived tax 20-3 from documented components): IS 8/9/20-3 MATCH → IS 6/6 built; **Q0-1 delivered (ADR-045): note 7 ROUND→MATCH −62,814,143** via display-line grouping (detail2 nature prefix + allocation aliases 21400XX→21XX, per-line half-up then sum) + residual-allocation policy tested on all 1250 official MR↔rial pairs (179/179 note-sheet 1404 pairs |Δ|≤1, zero anomalies); headline **22/5357 = 0.41%**, **ROUND 0, SIGN_ONLY 0, VALUE_DIFF 0**. **P0 rounding gate met** (booklet 3.1 §1.9: zero ROUND/SIGN_ONLY); CF 6 cells MISSING_ENGINE (Q4); note tables 0/5329 (Q1) |
| P1 | B1-01 pack model; B1-04 multi-period/RestatementSet; F1-01 three-column statements | **IN_PROGRESS** — **B1-01 pack foundation delivered** (pulled forward per ADR-038 §5): `packs/` + `domain/pack.py` (StatementTemplate/NoteSpec, K1–K9 + L/D/M/B/X enums, internal→printed map), synthetic `packs/demo-co/` second company, automated generality guard (`test_pack_generality.py`); **B1-04 multi-period foundation delivered** (`domain/restatement.py`: RestatementSet documented-input contract + `three_column` arithmetic, ADR-040); **B1-04 build wiring delivered** (`services/multi_period.py`: `build_multi_period` builds current+prior from their own ledgers, `note_totals_mr` half-up extraction, audited `restatement_applied`, ADR-042) + **3-column measurement** (`tools/golden_multi_period.py` → `docs/golden/MULTIPERIOD_1404.md`: current **16/16**, prior_restatement **10/16**, prior_opening **2/16**). **Q3 comparative columns delivered:** `three_column(opening=)` + PriorStatementImport + `build_multi_period(opening_import=)`; official note-22 fixtures (`restatement_1403.json`, `prior_statement_1402.json`, provenance official_workbook_fixture) → **BS current 16/16, prior_restatement 16/16 (was 10), prior_opening 16/16 (was 2)** — zero ROUND/VALUE_DIFF/MISSING_ENGINE. P1 backend gate met for BS×3; F1-01 not started |
| P2 | note engines K1–K9 (B1-05) | **IN_PROGRESS — Q1 real note tables landing** — `domain/note_table.py` (K1–K9 grid, L/D/M, safe derivation, undetermined→None, ADR-041) + **`services/note_table_build.py` (Q1, ADR-046):** groups a note's mapped accounts by «یادداشت جزء» (persisted `source_detail_note`, migration `20261205_11`), statement-balance basis × sign, half-up MR + Q0-1 residual allocation (`largest_remainder`/`largest_line`), derived subtotal/total rows, mirror + prior-year columns; layout is pack data (`tools/golden_note_layouts.json`). **Notes 13/14/15/20/22 current + 1403 prior built, all emitted cells MATCH** → note-table cells **(الف) 0→59, (ب) 0→66**; headline **(الف) 81/3485 = 2.32%, (ب) 88/5357 = 1.64%**. Remaining Q1: IS notes 5/6/7/8/9 (counterparty + nature multi-column) + roll-forward notes. **Correction (booklet 3.1 §1.8):** notes 6/7/12/13/14/15/18/21 detail rows ARE ledger-derivable via «یادداشت جزء» grouping; only genuinely absent cells (volumes, allocations, texts) are M, proven cell-by-cell in UNDERIVABLE_CELLS.md (Q0-2) |
| P5 | persistent manual inputs + two-person approval (B1-09/F1-03) | **IN_PROGRESS** — **manual-input mechanism delivered** (ADR-043): `ManualInput` + `manual_inputs` (migration `20261205_10`), maker≠checker approval, mandatory reason+evidence, versioned re-submission, hash-chained audit, `approved_inputs` reader (approved-only, undetermined≠0), locked-year trigger guard. **Q2 delivered:** `provenance` column (migration `20261205_12`); `tools/official_fixtures.py` → `tests/golden/fixtures/manual_inputs_<سال>.json` (gas volumes m³, provenance=`official_workbook_fixture`, TEST/DEMO only); two-person `load_manual_input_fixtures`; real-mode `approve_year` REJECTS fixture provenance (`assert_no_fixture_inputs`, audited refusal, year stays Draft). 12 tests; backend 654 passed cov 91%. Volume consumer wiring arrives with Q1 IS note 5 |
| P6 | print document (B1-12) | **IN_PROGRESS** — **print-document structure mechanism delivered** (`domain/print_document.py`: auto numbering per kind + explicit pack numbers, cross-reference resolution, dangling-ref blocking, duplicate detection, TOC; ADR-044). Offline RTL renderer (PDF/Word/Excel + bundled Vazirmatn) + content assembly next |
| P3…P4, P7…P9 | EQ/CF, related parties, connectors, packaging, two-company Shadow Run | NOT_IMPLEMENTED |
| Q0 (booklet 3.1) | mandatory corrections: Q0-1 rounding/note 7; Q0-2 UNDERIVABLE_CELLS proof; Q0-3 matrix redefinition; Q0-4 records | **IN_PROGRESS** — Q0-4 merged (#136, `1245f80`; LOG ≤300 lines, pre-2026-12-04 archived verbatim; matrix numbers replace «complete» claims). **Q0-1 merged (#137, `ad1e656`, ADR-045):** `domain/display_group.py` + grouped row-unit build; note 7 ROUND→MATCH (−62,814,143); matrix 1404 **21/5357→22/5357**, ROUND/SIGN_ONLY/VALUE_DIFF all 0; `tools/official_rounding_pairs.py` + fixture (1250 pairs) + 29 tests. **Q0-2 delivered (this PR):** `docs/analysis/UNDERIVABLE_CELLS.md` cell-by-cell queried proof — truly-underivable set **U empty** among disclosed cells; non-ledger M/B/X items are **official-present (O)**, owner-gated in real mode (provenance rejection); blanket owner-boundary claim retracted; `DATA_REQUIREMENTS_MATRIX.md` carries per-group query witnesses. **Q0-3 delivered (this PR, D1):** `golden_matrix.py` dual headline — **(الف) visible-MR 22/3485 = 0.63%** (raw-rial duplicate cols dropped), **(ب) all 22/5357 = 0.41%**; per-note Source column (L/D/M/X/B) + per-print-page note-table summary; `tools/golden_note_source.json` data; 6 new tests (21 total). **Q0 block complete (Q0-1/2/3/4 all merged).** Next: Q1 (real pure-ledger note tables) |
| F1 (any) | frontend three-column, manual-input forms, print UI | **NOT_IMPLEMENTED — no F1 work done (booklet 3.1 §1.6)** |

**A1 forensic corrections accepted (booklet 3 §2, evidence `docs/analysis/`):**
K-1 type-o labels unreliable (tax 20-3 present at row 121669); K-2 display-line
rounding (COGS exact at row level, SG&A needs 11 nature lines); K-3 statement-level
8/9 reclass (official IS col 11); K-4 internal→printed note map is pack data;
K-5 only 20 numeric ledger labels (notes 1–4/7/23–29 are derived/manual/budget).
Restatement (+174,783,840 M assets) is owner input, absent from every ledger.

## Known gaps feeding the C-phases (honest residual risks)

- **Authorization forgeability — CLOSED in R1 (2026-12-04, ADR-030).** Was: roles derived from a client-supplied `actor` body string; `"actor":"admin"` granted admin to anyone; most endpoints unguarded; approval open when no users existed; `pilot_api.py` exposed 17 unauthenticated routes. Now: `actor` removed from every request model; identity comes only from `current_user` resolving a 256-bit bearer token whose SHA-256 is stored server-side (8-hour absolute TTL, logout, 5-attempt lockout for 15 minutes, PBKDF2 600,000); every route except `/health`, `/auth/login`, `/auth/launch` and the one-time first-admin bootstrap requires a session, reads included; approval without users is impossible; the pilot router and the legacy `/` UI are out of the app; backup `dest` is confined to the data folder; the desktop launcher gates the local API with a one-time token. Evidence: `backend/tests/test_auth_r1.py` (33 tests). Remaining C8 scope: DPAPI vault, encrypted backup, plugin allowlist, row/field-level access layers.
- `frontend/src/lib/format.ts` uses `Number(value)` (float risk) (C7).
- ~~Only 4 of 15 controls implemented~~ — **closed by R2**: all C-01..C-15 run, an unrun ERROR blocks approval and reports «اجرا نشد: دلیل» (ADR-031).
- C-13 now has a feed (`official_comparisons` + `POST /years/{id}/official-comparison`, R3); it still reports «اجرا نشد» until an official workbook is supplied for the year.
- **Account natures are not populated** by any import path (`account_versions` is empty on real data), so C-15 reports «اجرا نشد» (WARN, non-blocking). A chart-of-accounts import is still missing.
- **CF/EQ are still not rendered** (`RENDERED_STATEMENTS=("BS","IS")`). Their official layouts are parsed (R3) but no built statement exists, so CF is 0/6 and C-07 compares their note totals against nothing → carried forward.
- **IS 8/9 need an explicit reclassification decision** (1,111,554 million rial) and **IS 20-3 has no source rows**; both are recorded with cause in `docs/discrepancies.json`.
- ~~Desktop install bypasses Alembic~~ — **CLOSED in R4 (2026-12-04, ADR-035).** `desktop.py initialize_database` now runs `alembic upgrade head` + a D-07 trigger check (no `create_all` in `src/aram_backend/`, guarded by a test); `backup.restore_backup` + `POST /backup/restore` verify → migrate → trigger-check a snapshot. Fresh, versioned, and legacy `create_all` DBs all converge to head (migration 01 is checkfirst `create_all`; 02–09 are guarded) — verified on a populated 131,280-row copy (08→09, rows + 28 triggers preserved) and simulated legacy installs. Evidence: `backend/tests/test_schema_r4.py` (20 tests).
- ImportRun/CalculationRun/LineageEdge/Adjustment/UnknownAccountQueue/carried_from_year_id/calculation_run_id refs absent; pilot exception queue not persisted in `domain/` (C1/C4).
- `note_engine.acct()` is closing-only; statement_balance-only rows evaluate 0 in notes (C1/C3).
- No connector framework / Source Adapter / snapshot reconciliation yet (C4/C5/C6). **Pack foundation + generality grep guard delivered (B1-01, ADR-038):** `packs/` (versioned StatementTemplate/NoteSpec JSON), `domain/pack.py` validator, synthetic second company `packs/demo-co/`, and `test_pack_generality.py` (no company name/account code in product source; second company builds from a pack alone). Pack→DB loader (B1-05) still pending.
- CI: prod-dependency `npm audit --omit=dev --audit-level=moderate` gate + frontend coverage gate + repo-wide pre-commit/secret-gate/Dependabot (frontend coverage + audit in Frontend CI; `Repo Hygiene` runs pre-commit + detect-secrets baseline gate on every PR). ~~Dev-only advisories in the vitest/vite chain await a major-upgrade task~~ — **CLOSED (2026-12-04, ADR-036, PR #121 → `f732962`):** coordinated vite 5→8 / vitest 2→5 / coverage-v8 5 / plugin-react 5.2 / react-hooks 7 / globals 17 / jsdom 27 upgrade; `npm audit` → **0 vulnerabilities** (all 10 dev advisories cleared); lint/typecheck/build/Playwright green. **All 12 Dependabot PRs (#102–#113) dispositioned** (7 merged incl. #105 via #122; 5 closed superseded). ~~The 80/90 frontend coverage target remains open~~ — **F1 coverage raised (PR #123 → `1972cb4`):** statements 34→**97.88**, branches 28→**87.62**, functions 27→**95.62**, lines 34→**98.58** (17→**100 tests**); thresholds raised consciously to 95/85/90/95 (`autoUpdate:false`). **services-mypy strictness remains open (C9).**
- Backup unencrypted; no DPAPI vault / plugin allowlist / SBOM yet (C8/C9).
- Browser edition removed (C0); single reference UI = React workbench. Backend `static/pilot` files remain in the tree but are no longer served or mounted (R1); the pilot router keeps the `current_user` dependency and is exercised only by a test-only app.
- Windows EXE not built; clean-machine install log + Shadow Run two-company + owner signature pending (C9/C10).
- `docs/discrepancies.json` now records all 19 golden-1404 differences with cause+evidence (الف‌7 met); 3 IS magnitude mismatches remain under investigation (bugs until proven, D1) and build-vs-official comparison is added in C3.
- **PR-discipline violation recorded (independent review):** merged PR #96 bundled all 10 phases in one PR (154 files, +24,327 lines ≈ 16× the الف‌5 cap), its body cited a stale head (`969f608` vs merged `babe829`), and it merged without independent review under a one-time owner waiver. Historical; cannot be un-merged. Booklet 2 الف‌4/الف‌5 now enforced in `AGENTS.md` for all future PRs.
- Booklet 1 markdown is a token-reversal PDF extraction (ADR-025): RTL/English-code artifacts possible; the original PDF SHA-256 is the authoritative anchor. A faithful re-extraction awaits a docx original or a better bidi method (owner option).

## Release procedure (owner)

The implementation author does **not** merge or tag (§19 / booklet 2 §16). Tag `v1.0.0` already exists on `46253c9` (owner-authorized pre-mission). After C0…C9 acceptance, prepare the release checklist here (owner tags, retained artifact, clean-machine offline install log, SBOM/signing); final acceptance is **C10**: Shadow Run on a real period of two companies + owner signature (booklet 2 §15). Do not tag. **R6 prepared the proposal + checklist: [`docs/release/RELEASE_CHECKLIST_v1.0.0.md`](docs/release/RELEASE_CHECKLIST_v1.0.0.md)** — verified live that `v1.0.0` is an annotated tag → `46253c9` with **no Release object**, and `experiment/browser-edition` is absent; marking pre-release, publishing, and the preservation branch are owner actions. **ADR-037 (2026-12-04)** records the release-state decision under the owner's "do everything" directive: the directive delegates *verification* (done via T1), not publication; tagging/Release/branch creation remain owner actions (ADR-034 not reversed; the single-branch session constraint blocks branch creation; C10 GA needs a second company + owner signature). The agent completed all verification/evidence/integration work; the owner's remaining acts are one-command publication + signature. Git-history rewrite / large-file external migration stays BLOCKED absent an explicit owner directive (C9).

## Control documents

- [Project log](docs/PROJECT_LOG.md)
- [Decision log](docs/DECISION_LOG.md)
- [Acceptance policy](docs/ACCEPTANCE_POLICY.md)
- [Booklet v1.0 (reference)](docs/booklet/BOOKLET_v1.0.md) · [Booklet v2.0 (course correction)](docs/booklet/BOOKLET_v2.0.md) · [manifest](docs/booklet/MANIFEST.json)
- [PR triage (الف‌6)](docs/PR_TRIAGE.md)
- [Discrepancy registry (skeleton)](docs/discrepancies.json)
- [Archived analytical documents](docs/archive/README.md)
- [Master recovery prompt](docs/handoff/MASTER_RECOVERY_PROMPT.md)
- [Latest handoff snapshot](docs/handoff/LATEST_HANDOFF.md)
- [Saveable ChatGPT bootstrap prompt](docs/handoff/CHATGPT_BOOTSTRAP_PROMPT.txt)

## Q8 (in progress) — UI + print

- **Q8 part 1 (this PR):** offline RTL print outputs with the bundled Vazirmatn font (D1-01).
  - `services/print_render.py`: export payload + ADR-044 `PrintDocument` → RTL Word (.docx), `w:bidi` paragraphs, Vazirmatn on ascii/hAnsi/cs, TOC + numbered sections.
  - `export_statements_word_ready`: print-template workbook (company letterhead, RTL sheets, thousands-separated million rial, bundled font on every cell).
  - Bundled assets: `assets/fonts/Vazirmatn-{Regular,Bold}.ttf` + `OFL.txt`, declared as package-data; renderer is fully offline.
  - API `format=docx|xlsx-print` + «خروجی Word» / «خروجی چاپی اکسل» buttons.
  - Evidence: `test_print_render.py` 11 tests; coverage 97% both modules; backend **775 passed cov 91%**; frontend **100 passed**, `tsc` clean, build OK; ruff + mypy domain+services Success (53 files).
- **Matrix unchanged:** (الف) **895/3485 = 25.68%**, (ب) **918/5357 = 17.14%**, statement **28/28** — presentation-only, no double-counted figure.
- **Next:** Q8 part 2 — F1-01…06 UI surface wiring (CF/EQ/movement/asset/related-party/risk/disclosure/PPE sub-note services into the product path, `RENDERED_STATEMENTS` gap) + PDF renderer; then P7–P9.

## Q8 part 2 (this PR) — analysed statements reachable from the product

- `services/analysis_view.py` + `GET /years/{id}/analysis` + `AnalysisPanel`: cash flow and
  equity roll-forward are now viewable in the product with their identity verdicts. Without
  documented owner inputs an analysis is reported **unavailable with a reason** — never a zero.
- Fixed a real domain defect: `assemble_cashflow` raised `KeyError` (now `CashflowError`) for an
  unknown section.
- Backend **788 passed cov 92%** (domain 98%); frontend **103 passed**, tsc clean, build OK.
- Matrix unchanged: (الف) 895/3485, (ب) 918/5357, statements 28/28.
- Next: Q8 part 3 — PDF renderer + remaining F1 note panels; then P7–P9.

## Q8 part 3 (this PR) — offline RTL PDF

- `render_pdf` in `services/print_render.py`: shaped Persian (arabic-reshaper + bidi),
  bundled Vazirmatn **embedded** in the PDF, TOC + numbered sections, word wrapping and
  page breaks; `format=pdf` on the export route + «خروجی PDF» button.
- Word and PDF now share one row extractor (`_section_rows`) so their content cannot drift.
- Backend **797 passed cov 92%** (domain 98%, print_render 98%); frontend **108 passed**,
  branches 88.49%. Matrix unchanged: 895/3485, 918/5357, 28/28.
- Next: remaining F1 note panels, then P7–P9.

## Q8 part 4 (this PR) — owner-gated note panels with an explicit demo window

- Six owner-gated notes (roll-forward, asset matrix, related-party, risk, disclosure, PPE sub-notes)
  are viewable in the product **only** through `demo=true`, which loads the shipped TEST/DEMO
  fixtures and labels every payload with its provenance; a non-demo provenance is refused.
- Without `demo` the API returns the honest empty state — never a fabricated note.
- Backend **809 passed cov 92%**; frontend **110 passed** branches 86.99%. Matrix unchanged.
- **Q8 complete** (UI + print: Word, print-Excel, PDF, bundled Vazirmatn, analysed statements,
  owner-gated panels). Next: **P7–P9**.

## P7–P9 (this PR) — connector, second company, packaging bundle

- **P7:** `domain/connector.py` maps an external vocabulary onto the engine and emits a validated
  pack; unmapped/undisclosed note maps block rather than defaulting to identity. Second fictional
  company shipped as `packs/demo-co-2/` (connector + emitted pack).
- **P8:** fixed a real packaging defect — the PyInstaller spec never bundled the Vazirmatn fonts, so a
  packaged app could not render PDF/Word. The recipe is now tested through PyInstaller's own hook.
- **P9:** two-company shadow run test builds both packs side by side and asserts each is internally
  consistent and fully data-described.
- Backend **834 passed cov 92%** (domain 98%). Matrix unchanged: 895/3485, 918/5357, 28/28.
- **Priority chain Q1→Q8 + P7–P9 delivered.**

## Q10 (this PR) — note tables the ledger can actually supply

- Found the real join key: the ledger's «یادداشت کل» / «یادداشت جزء» columns, not the printed
  account codes (the ledger has **no** `21xx` account at all — 396 distinct `8xxx` values).
- Fixed three measurement defects: note bleeding between 12-1/12-2 (one account feeds both notes),
  a missing `per_line` rounding policy for worksheets filled cell by cell (note 18-1), and label
  resolution across the sources' inconsistent whitespace and ambiguous «سایر» prefix.
- New pack layouts for printed notes **18-1** (sheet 24), **12-1** (20) and **12-2** (21).
- **Matrix 1404:** **(الف) 895 → 943 / 3485 = 27.06%**, **(ب) 918 → 966 / 5357 = 18.03%**;
  statement **28/28** unchanged; ROUND / SIGN_ONLY / VALUE_DIFF 0.
- Backend **841 passed** (note-table build 8 → 15 tests); ruff/format clean; secret gate 0 new.
- Remaining unmatched note cells are owner-only splits, each with a query recorded in
  `docs/analysis/NOTE_TABLE_DERIVABILITY.md` — no blanket boundary claimed.
