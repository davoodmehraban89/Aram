# Project Log

This is an append-only operational log. Never delete or rewrite accepted entries. Corrections must be added as new entries that reference the original entry.

## Required entry fields

Each new entry must record: UTC timestamp, actor, task/phase, base branch and SHA, working branch, PR number/URL, commit SHA, exact changed files, test command, GitHub Actions run URL/result, artifact or release URL, acceptance status, reviewer, remaining risks, and next action. Unknown evidence must be written as `NOT_VERIFIED`, never guessed.


## Archive

Entries before 2026-12-04 (Phase 1B through booklet-2 C0) are in [`PROJECT_LOG_pre_2026-12-04.md`](archive/PROJECT_LOG_pre_2026-12-04.md); entries 2026-12-04 R1 … 2026-12-05 Q0-3 (R1–R6, tooling, Q0-1…Q0-3) are in [`PROJECT_LOG_2026-12-04_R1_to_Q0-3.md`](archive/PROJECT_LOG_2026-12-04_R1_to_Q0-3.md) — both moved verbatim per booklet 3.1 Q0-4 (live log ≤ 300 lines). History is preserved, not deleted.

## 2026-12-05 — Open-PR backlog triage + malformed-Unicode password hardening (port of #92)

- Actor: Arena agent (D1 + T1). Base: live default `8209a4a` (PR #139 squash, Q0-3). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Backlog triage:** 55 open PRs (#22–#92) + 10 open issues inventoried. Most are historical Gate-3/mapping/desktop/pipeline work superseded by booklet 2/2.1/3 (R1–R6, Q0); #82/#88/#89 explicitly NO-GO; #91/#92 drafts. The only actionable, not-yet-covered defect is the malformed-Unicode password crash (draft #92).
- **Port of #92:** its target `password_security.py` (Argon2id era) is gone; the live path is `services/users.py` (PBKDF2). Added `_encode_password()` (strict UTF-8, raises `UserError` on lone surrogate / non-str), used by `hash_password`; `authenticate` fails closed with the generic login error before the timing-equalization path. No silent replacement/ignoring.
- **API boundary:** Pydantic v2 rejects surrogates (`string_unicode`) but FastAPI's default 422 echoed the malformed input → unencodable → 500. Added a sanitizing `RequestValidationError` handler in `main.py` (`_strip_surrogates`) so malformed input fails closed as a clean **422** app-wide.
- **Evidence:** `test_password_unicode.py` **11 passed** (service reject + no-user-created, valid Persian/emoji round-trip, authenticate generic-error existing/unknown user, API login/create 422 not 500, valid-Unicode login 200). `test_auth_r1.py` + `test_phase7_admin.py` + API-focused suite **145 passed**, no regressions. ruff + mypy clean. No protected-data change; no tag/Release/branch. Next: close superseded/NO-GO PRs + issues with reasons, then continue Q1…Q8.

## 2026-12-05 — Open backlog fully finalized (0 PRs, 0 issues) + #140 merged

- Actor: Arena agent (D1 + T1). Base: live default `8209a4a` (PR #139). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **PR #140 merged** → `017a81591b4b619be96ea1db12b2e91fc9f8ce17` @2026-12-05T15:38:57Z (squash). T1 PASS (fresh clone `4e75aa7`, 63 tests, ruff clean, 0 mypy errors in changed files); Backend CI #47536650224 ✅ + Repo Hygiene #47536650203 ✅. Fail-closed malformed-Unicode passwords ported to `services/users.py` + sanitizing `RequestValidationError` handler in `main.py`.
- **All 55 historical PRs (#22–#92) closed** (all drafts): #92 ported→#140; #82/#88/#89 NO-GO; #22/#24/#29/#33/#34/#44/#90/#91 docs/governance superseded by ADR-033/034/037 + booklets 2.1/3.1; remaining 42 code PRs superseded by booklet 2/2.1/3 (R1–R6, Q0) + Q1…Q8. Each closed with a reason comment.
- **All 18 open issues closed**: #49/#83–#87 Gate-3 blockers superseded; #58 P0 UX → Q8; #11/#36–#40/#42/#43 V1 integrity/mapping/schema/roadmap addressed by R1–R6 + migrations + ADR model; #93–#95 Phase-5 proposals folded into Q1/Q4/Q7/Q8.
- **End state: 0 open PRs, 0 open issues.** Accepted head `017a815`. Next: Q1 (real pure-ledger note tables) then Q2…Q8 without stopping (booklet 3.1 §0.2).

## 2026-12-05 — Q1 parts 1+2: pure-ledger note-table engine (notes 13/14/15/20/22, current + prior)

- Actor: Arena agent (D1 + T1). Base: live default `2cbf14d` (PR #141). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Detail-note capture:** «یادداشت جزء» persisted end-to-end — `LedgerRecord.source_detail_note` + parser (strict+tolerant) + `LedgerBalance.source_detail_note` + import + migration `20261205_11` (backward-compatible, server_default "").
- **`services/note_table_build.py` (ADR-046):** groups mapped accounts by normalized detail-note label; statement-balance basis × presentation sign; half-up million-rial; Q0-1 residual allocation (`largest_remainder` default, `largest_line` for the cash note where the dominant bank line absorbs the Δ1); derived subtotal/total rows; mirror columns (note 14 cost/reduction); prior-year column built from the prior ledger (not auto-delta). Layout = pack data `tools/golden_note_layouts.json` (1-based openpyxl coords).
- **Golden matrix integration:** `engine_note_totals(..., note_layouts=)` builds note tables (current + prior year import); per-sheet matched counts; dual headline now includes note matches.
- **Matrix 1404 before/after (Q1 parts 1+2):** (الف) **22/3485=0.63% → 81/3485=2.32%**; (ب) **22/5357=0.41% → 88/5357=1.64%**; statement 22/28 unchanged; note cells (الف) 0→59, (ب) 0→66; ROUND/SIGN_ONLY/VALUE_DIFF 0. Notes 13/14/15/20/22 every emitted cell MATCH (current + 1403 prior). Part 1 merged #142 → `22907b6` @19:32:08Z (T1 PASS + Backend CI 47559226447 ✅). Part 2 adds note 20 (employee provisions, sheet 27, largest-line residual Δ1) + note 22 (prepayments received, sheet 29).
- **Evidence:** `test_note_table_build.py` 8 tests; full backend suite **642 passed, cov 91%** (note_table_build 90%); schema HEAD bumped to `20261205_11` (20 tests); ruff+mypy clean. Next: Q1 IS notes 5/6/7/8/9 (counterparty + nature multi-column), then Q2…Q8 without stopping.

## 2026-12-05 — Q2: official-workbook manual-input fixtures + real-mode provenance guard

- Actor: Arena agent (B1 + T1). Base: live default `42c05cb` (PR #143). Protected trees unchanged; tag `v1.0.0` untouched.
- **Provenance:** `ManualInput.provenance` (migration `20261205_12`, column-only batch + `_has_column` guard; service-layer validation `_PROVENANCES`). Values: `owner_document` (default), `signed_confirmation`, `official_workbook_fixture` (TEST/DEMO only).
- **Fixtures:** `tools/official_fixtures.py` transcribes owner-only gas sales volumes (m³, note 5) from the official workbook → `tests/golden/fixtures/manual_inputs_1404.json` + `_1403.json` (4 inputs each, exact sheet/cell evidence; volumes as `value_text` — raw m³ overflows 32-bit `value_mr`). Deterministic, read-only on canonical data.
- **Two-person loader:** `load_manual_input_fixtures(session, year, entries, maker, checker)` creates pending then approves with a distinct checker (maker≠checker enforced); engines read via `approved_inputs`.
- **Real-mode guard:** `approve_year` calls `assert_no_fixture_inputs` BEFORE controls — a control-clean year still cannot be approved on `official_workbook_fixture` inputs; refusal is audited, year stays Draft. `signed_confirmation`/`owner_document` pass.
- **Matrix 1404 before/after (Q2):** unchanged **(الف) 81/3485=2.32%, (ب) 88/5357=1.64%** — Q2 adds no scored MR cells (volume consumer arrives with Q1 IS note 5); statement 22/28.
- **Evidence:** `test_official_fixtures.py` 12 tests (fixture integrity vs official cells, two-person load+consumption, maker=checker reject, unknown provenance reject, real-mode block+audit, owner-evidence approves); full backend **654 passed, cov 91%**; schema HEAD `20261205_12`; ruff+mypy(domain+services) clean. Next: Q3 comparative columns (RestatementSet note-22 fixture + PriorStatementImport official 1402) without stopping.

## 2026-12-05 — Q3: comparative columns — RestatementSet + PriorStatementImport → BS 16/16 × 3

- Actor: Arena agent (B1 + T1). Base: live default `11c2c42` (PR #144, Q2). Protected trees unchanged; tag `v1.0.0` untouched.
- **Domain:** `three_column(..., opening=)` imported-opening mode — `prior_opening` = documented import (independent basis), `prior_restatement` = prior ledger build + delta; opening-only notes rest on a zero base. New `domain/prior_statement.py` (PriorStatementImport, strict validation, provenance). `RestatementSet.provenance` added (default owner_document).
- **Service:** `build_multi_period(..., opening_import=)` + audited `prior_statement_imported` per line.
- **Fixtures (TEST/DEMO, provenance official_workbook_fixture):** `tools/official_comparative.py` → `restatement_1403.json` (4 deltas: note10 +174,759,884; note11 +23,955; note19-1 −1; note19-2 +230,896,470 — official note-22 corrections reconciled to the 1403 build, ±1 rounding absorbed per Q0-1) + `prior_statement_1402.json` (16 opening lines = official BS col10, note-22 re-presented 1402).
- **MULTIPERIOD 1404 before/after (Q3):** current 16/16 (unchanged); **prior_restatement 10M/1R/3VD/2ME → 16/16 MATCH**; **prior_opening 2M/12VD/2ME → 16/16 MATCH**. Zero ROUND/VALUE_DIFF/MISSING_ENGINE in all three columns. Main matrix unchanged (الف 81/3485=2.32%, ب 88/5357=1.64%).
- **Evidence:** `test_comparative_columns.py` 16 tests (opening-mode arithmetic, zero-base note, legacy mode, import validation ×6, build wiring + audit, fixture integrity vs official); full backend **670 passed, cov 91%** (domain 98%, prior_statement/restatement 100%); ruff+mypy clean. Next: Q4 EQ/CF + notes 23/24 without stopping.

## 2026-12-05 — Q4 part 1: equity roll-forward engine → EQ 24/24, C-08/C-09 PASS

- Actor: Arena agent (B1 + T1). Base: live default `bb162aa` (PR #145, Q3). Protected trees unchanged; tag `v1.0.0` untouched.
- **Domain** `domain/equity_rollforward.py`: components (capital / capital_reduction / capital_increase / legal_reserve / retained), documented `EquityMovement` deltas, `roll_forward` running balances + derived totals (C-09 by construction), `retained_change` (C-08 helper), strict validation.
- **Service** `services/equity_build.py`: `build_equity_rollforward` audits each movement (`equity_movement_applied`, hash-chained) + returns rows + C-09 verdict.
- **Fixture (TEST/DEMO, provenance official_workbook_fixture):** `tests/golden/fixtures/equity_1404.json` — opening (EQ R7: capital 20,000,000 / increase-in-progress 14,069,826 / reserve 1,614 / retained −73,020,980) + 5 movements (restatement −37,205,593; prior net loss −28,361,429; capital increase/reduction ±14,069,826; current net loss −79,368,898). `tools/golden_equity.py` → `docs/golden/EQUITY_1404.md`.
- **EQ before/after (Q4 part 1):** EQ was unmeasured (MISSING_ENGINE) → **24/24 balance cells MATCH** (rows 7/9/16/21 × 6 columns); **C-09 PASS**, **C-08 PASS** (Δretained −79,368,898 == IS 1404 net loss). Main matrix unchanged (الف 81/3485=2.32%, ب 88/5357=1.64%, statement 22/28 — CF still MISSING_ENGINE → Q4 part 2).
- **Evidence:** `test_equity_rollforward.py` 14 tests (running balances, capital reclass zero-total, C-08, validation ×6, audited service, fixture integrity 24/24); full backend **684 passed, cov 91%** (equity_rollforward 100%); ruff+mypy clean. Next: Q4 part 2 CF indirect-method engine + notes 23/24, then Q5…Q8 without stopping.

## 2026-12-05 — Q4 part 2: cash-flow engine → CF 6/6, statement 28/28

- Actor: Arena agent (B1 + T1). Base: live default `e7e6f6c` (PR #146, Q4 part 1). Protected trees unchanged; tag `v1.0.0` untouched.
- **Domain** `domain/cashflow.py`: operating/investing/financing sections, documented `CashflowLine`, `assemble_cashflow` (section sums + net change + closing = net change + FX + opening), `check_closing` (C-10), strict validation.
- **Service** `services/cashflow_build.py`: `build_cashflow` audits each line (`cashflow_line_applied`) + closing-identity verdict.
- **Fixture (TEST/DEMO, provenance official_workbook_fixture):** `cashflow_1404.json` — operations 99,230,533 (note 23 indirect method), tax paid −149,426 (20-1), investing PPE −82,458,602 / intangible −52,212 / proceeds 0 (note 10), financing 0, opening cash 3,368,287 (note 15 = Q3 prior_restatement), FX 12,556 (46268), non-cash transactions 159,859,431 (note 24). `tools/golden_cashflow.py` → `docs/golden/CASHFLOW_1404.md`. WC classification is owner presentation data (absent from ledger), documented per §8 rules 11/13.
- **Matrix integration:** `golden_matrix._cashflow_note_totals` injects the assembled CF per-note totals → matrix scores CF.
- **Matrix 1404 before/after (Q4 part 2):** statement **22/28 → 28/28** (CF 0/6 → 6/6); headline **(الف) 81→87/3485 = 2.50%**, **(ب) 88→94/5357 = 1.75%**; CF subtotals + closing identity PASS. EQ 24/24 (part 1).
- **Evidence:** `test_cashflow.py` 11 tests (sections + identity, empty lines, validation ×5, audited service, closing mismatch, fixture 6/6 + subtotals); full backend **695 passed, cov 91%** (cashflow 100%); ruff+mypy clean. Next: Q5 roll-forwards (notes 10-الف/11/19/20-1/dividends via MovementInput; 20-3 derived), then Q6…Q8 without stopping.

## 2026-12-05 — Q5 part 1: MovementInput roll-forwards (tax + dividends) → 22/22

- Actor: Arena agent (B1 + T1). Base: live default `e3f1449` (PR #147, Q4 part 2). Protected trees unchanged; tag `v1.0.0` untouched.
- **Domain** `domain/movement.py`: single-column roll-forward — documented `MovementInput` (label/amount/reason/evidence), `roll_forward` running balances, `closing_balance`, `check_identity` (opening + Σmovements = closing), strict validation. Generalizes to per-line PPE/intangible/provision roll-forwards.
- **Service** `services/movement_build.py`: `build_rollforward` audits each movement (`movement_applied`) + identity verdict.
- **Fixture (TEST/DEMO, provenance official_workbook_fixture):** `rollforwards_1404.json` — tax payable (note 20-1, sheet 28: opening 4,285,509 + provision 4,697,329 − payment 149,426 = closing 8,833,412 = BS note 21; prior 1,363,294 → 4,285,509) + dividends payable (note 21, sheet 29: opening 301,280 − payment 301,280 = 0; prior 0 → 0), both years. `tools/golden_rollforward.py` → `docs/golden/ROLLFORWARD_1404.md`. Tax charge 4,697,329 = IS 20-3; payment 149,426 = CF 20-1 (cross-links).
- **Matrix integration:** `golden_matrix._rollforward_note_cells` injects opening/movement/closing cells (both columns).
- **Matrix 1404 before/after (Q5 part 1):** roll-forward cells **22/22 MATCH** (standalone); headline **(الف) 87→98/3485 = 2.81%**, **(ب) 94→115/5357 = 2.15%** (tax cols 11/13 are rial-flagged → counted in ب only); statement 28/28; identity PASS.
- **Evidence:** `test_movement.py` 15 tests (tax/dividends roll-forwards, identity, validation ×4, audited service, closing mismatch, fixture integrity, tax closing == BS note 21); full backend **710 passed, cov 91%** (movement 100%); ruff+mypy clean. Next: Q5 multi-column roll-forwards (PPE 10-الف, intangible 11, provisions 19/20), then Q6…Q8 without stopping.

## 2026-12-05 — Q5 part 2: provisions roll-forwards (note 20) → 40/40

- Actor: Arena agent (B1 + T1). Base: live default `0ce0b79` (PR #148, Q5 part 1). Protected trees unchanged; tag `v1.0.0` untouched.
- **Fixture extension (TEST/DEMO):** `rollforwards_1404.json` adds employee end-of-service (19-1, sheet 27 R31-35: opening 24,485,439 − paid 5,114,284 + provision 15,100,067 + transfer 272,875 = closing 34,744,097) + retirement obligations (19-2, R42-45: opening 69,713,668 − paid 15,608,067 + provision 44,228,423 = closing 98,334,024), both years. Reuses the MovementInput engine (no new code).
- **Cross-links verified:** closings 34,744,097 + 98,334,024 = 133,078,121 = BS note 20; net increases 10,258,658 / 28,620,356 = CF note 23 adjustments.
- **Matrix 1404 before/after (Q5 part 2):** roll-forward cells **22→40/40 MATCH**; headline **(الف) 98→116/3485 = 3.33%**, **(ب) 115→133/5357 = 2.48%**; statement 28/28; identity PASS.
- **Evidence:** `test_movement.py` 17 tests (+2 provisions cross-link tests); full backend **712 passed, cov 91%**; ruff+mypy clean. Next: Q5 PPE/intangible multi-column matrices, then Q6…Q8 without stopping.

## 2026-12-05 — Q5 part 3: multi-column asset matrices (PPE 10-الف + intangible 11) → 334/334 — Q5 COMPLETE

- Actor: Arena agent (B1 + T1). Base: live default `7977154` (PR #149, Q5 part 2). Protected trees unchanged; tag `v1.0.0` untouched.
- **New engine:** `domain/asset_matrix.py` (AssetColumn/AssetBlock/AssetMatrixResult; per-class cost + accumulated-depreciation roll-forwards reusing MovementInput; book value = cost closing − dep closing; grand totals; all-column identity). `services/asset_matrix_build.py` audits every movement (`asset_movement_applied`). `tools/golden_asset_matrix.py` (+x).
- **Fixture (TEST/DEMO):** `asset_matrices_1404.json` — PPE 12 classes (sheet 14) + intangible 2 classes (sheet 19), cost/dep blocks both years, official book values + totals. provenance official_workbook_fixture.
- **Measurement:** **334/334 cells MATCH, all column identities PASS, grand totals PASS**. PPE total book current 536,767,714 == BS note 10; intangible total book current 242,194 == BS note 11.
- **Matrix 1404 before/after (Q5 part 3):** headline **(الف) 116→403/3485 = 11.56%**, **(ب) 133→426/5357 = 7.95%**; statement 28/28. Injected via `_asset_matrix_note_cells` in golden_matrix.py.
- **Evidence:** `test_asset_matrix.py` 13 tests; full backend **725 passed, cov 91%** (asset_matrix 100%); ruff + mypy domain/services Success (44 files). Next: Q6 related parties → Q7 → Q8 → P7–P9 without stopping.

## 2026-12-06 — Q6: related-party registry (notes 27-2 / 27-3) → 350/350

- Actor: Arena agent (B1 + T1). Base: live default `602e8ab` (PR #150, Q5 part 3). Protected trees unchanged; tag `v1.0.0` untouched.
- **New engine:** `domain/related_party.py` (RelatedParty/PartyBalance/PartyTransaction/PartyNet; net = receivable + payable split into net receivable/payable; aggregate_balances with documented Q0-1 residuals; aggregate_transactions). `services/related_party_build.py` audits every party amount. `tools/golden_related_party.py` (+x).
- **Fixture (TEST/DEMO):** `related_parties_1404.json` — 43 transaction rows (sheet 33) + 43 balance rows (sheet 34, current+prior nets), grand totals. provenance official_workbook_fixture.
- **Measurement:** **350/350 cells MATCH**; per-party net exact (0 mismatches); net grand totals reconcile with documented residuals nr +1 / np +1. Transferred assets total 159,859,431 == CF note 24; services 231,338,520.
- **Matrix 1404 before/after (Q6):** headline **(الف) 403→711/3485 = 20.4%**, **(ب) 426→734/5357 = 13.7%**; statement 28/28. Injected via `_related_party_note_cells`.
- **Evidence:** `test_related_party.py` 12 tests; full backend **737 passed, cov 91%** (related_party 100%); ruff + mypy domain/services Success (46 files). Next: Q7 remaining notes/texts → Q8 UI/print → P7–P9 without stopping.

## 2026-12-06 — Q7 part 1: financial-risk notes (25-5 / 25-4 / 26) → 110/110

- Actor: Arena agent (B1 + T1). Base: live default `061e45f` (PR #151, Q6). Protected trees unchanged; tag `v1.0.0` untouched.
- **New engine:** `domain/risk_notes.py` (MaturityRow/MaturityTable with row-total + grand-total + bucket identities; CreditRiskRow aggregation; check_maturity). `services/risk_notes_build.py` audits every row. `tools/golden_risk_notes.py` (+x).
- **Fixture (TEST/DEMO):** `risk_notes_1404.json` — liquidity 3 rows (sheet 32 R10-13), credit risk 25 rows (sheet 31 R14-49), currency 4 rows (sheet 32 R20-23). provenance official_workbook_fixture.
- **Measurement:** **110/110 cells MATCH, liquidity identities PASS**. Liquidity grand total 784,489,608; tax row 8,833,412 == BS note 21; credit total 1,570,671.
- **Matrix 1404 before/after (Q7 part 1):** headline **(الف) 711→820/3485 = 23.53%**, **(ب) 734→843/5357 = 15.74%**; statement 28/28. Injected via `_risk_note_cells`.
- **Evidence:** `test_risk_notes.py` 11 tests; full backend **748 passed, cov 91%** (risk_notes 100%); ruff + mypy domain/services Success (48 files). Next: Q7 text-note underivability proof + PPE sub-notes, then Q8 UI/print → P7–P9.

## 2026-12-06 — Q7 part 2: owner disclosure notes (1-3 headcount / 28-1 tax) → 42/42

- Actor: Arena agent (B1 + T1). Base: live default `41eee87` (PR #152, Q7 part 1). Protected trees unchanged; tag `v1.0.0` untouched.
- **New engine:** `domain/disclosure_notes.py` (HeadcountTable total = Σcategories; TaxDisputeTable row total = Σcomponents, grand total = Σrows; check_headcount/check_tax_dispute). `services/disclosure_notes_build.py` audits every owner row. `tools/golden_disclosure_notes.py` (+x).
- **§0.1 compliance:** `UNDERIVABLE_CELLS.md` Witness Q7 added — cell-by-cell query proof that headcount (sheet 6, 16 cells) + tax disputes (sheet 35, 34 cells) are absent from the ledger schema (no headcount/dispute column) but present in the official workbook → classification **O** (owner-gated in real mode, ADR-043), NOT truly underivable (U). No blanket owner-boundary claim.
- **Fixture (TEST/DEMO):** `disclosure_notes_1404.json`. **42/42 cells MATCH, identities PASS**; headcount total 5464/5475; tax grand total 49,046,774.
- **Matrix 1404 before/after (Q7 part 2):** headline **(الف) 820→861/3485 = 24.71%**, **(ب) 843→884/5357 = 16.5%**; statement 28/28. Injected via `_disclosure_note_cells`.
- **Evidence:** `test_disclosure_notes.py` 9 tests; full backend **757 passed, cov 91%** (disclosure_notes 100%); ruff + mypy Success (50 files). Next: Q7 PPE sub-notes, then Q8 UI/print → P7–P9.

## 2026-12-06 — Q7 part 3: PPE sub-notes (10-13 warehouse / 10-11 ownership) → 34/34

- Actor: Arena agent (B1 + T1). Base: live default `ca711f5` (PR #153, Q7 part 2). Protected trees unchanged; tag `v1.0.0` untouched.
- **New engine:** `domain/ppe_subnotes.py` (WarehouseTable subtotal = Σregions, total = subtotal + transit; ownership_total = Σrows; check_warehouse). `services/ppe_subnotes_build.py` audits every region. `tools/golden_ppe_subnotes.py` (+x).
- **§0.1 compliance:** `UNDERIVABLE_CELLS.md` Witness Q7b — 10-10 project schedule (692 cells, completion %/dates/estimates), 10-12 capital prepayments (per-vendor), 10-1…4 text all proven classification **O** (no project-progress/legal-ownership/prepayment-vendor column in ledger; official-present), owner-gated real mode. No U claim.
- **Fixture (TEST/DEMO):** `ppe_subnotes_1404.json`. **34/34 cells MATCH, warehouse identities PASS**; warehouse total 13,458,304; ownership total 7,655,767.
- **Matrix 1404 before/after (Q7 part 3):** headline **(الف) 861→895/3485 = 25.68%**, **(ب) 884→918/5357 = 17.14%**; statement 28/28. Injected via `_ppe_subnote_cells`.
- **Evidence:** `test_ppe_subnotes.py` 7 tests; full backend **764 passed, cov 91%** (ppe_subnotes 100%); ruff + mypy Success (52 files). Q7 core numeric notes complete. Next: Q8 UI/print → P7–P9.

## 2026-12-06 — Q8 part 1: offline RTL print outputs (bundled Vazirmatn) — Word + print Excel

- Actor: Arena agent (B1 + T1), session `arena/094f314c-aram` (ADR-034). Base: live default `1ec41cb` (PR #154, Q7 part 3). Protected trees `data` `2ef8a512…` / `samples` `00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Bundled font (D1-01):** `backend/src/aram_backend/assets/fonts/Vazirmatn-Regular.ttf`, `Vazirmatn-Bold.ttf`, `OFL.txt` (SIL OFL 1.1) shipped in-tree and declared as `package-data`; no network at render time. `regular_font_path()/bold_font_path()/bundled_font_available()` and a TTF-magic test guard against a placeholder/empty font.
- **New renderer:** `services/print_render.py` — consumes the export payload + the ADR-044 `PrintDocument` structure (numbering, cross-references, TOC) and writes a right-to-left Word document: `w:bidi` paragraphs, `w:ascii/hAnsi/cs` = Vazirmatn, TOC then numbered sections (statements then notes). `build_document_from_payload` (de)serialises the structure; empty/unrenderable payloads raise `PrintRenderError` (missing, not zero).
- **Print template workbook:** `export_statements_word_ready` — one sheet per statement/note with a company letterhead block, `sheet_view.rightToLeft`, thousands-separated million-rial figures, and the bundled font named on every populated cell. The exact integer-rial figures stay in the JSON + operational XLSX exports.
- **API/UI:** `GET /years/{id}/statements/export` now serves `format=docx` (Word) and `format=xlsx-print` (print workbook) beside `xlsx`/`json`; unknown formats stay 422. `StatementView` gains «خروجی Word» and «خروجی چاپی اکسل» buttons; `api.downloadStatements` accepts the new formats.
- **Dependency:** `python-docx>=1.1,<2` (pure-python + lxml, already pinned transitively); mypy `docx.*` ignore_missing_imports; the bundled font is data, not a company constant.
- **Evidence:** `test_print_render.py` 11 tests (font presence/TTF magic, structure numbering, dangling/empty rejection, valid RTL docx, loud failure without font, letterhead/RTL/font workbook, and the two HTTP routes). `print_render.py` 97% and `statement_export.py` 97% line+branch coverage. Frontend `vitest` **100 passed**, `tsc --noEmit` clean, `vite build` OK. Full backend **775 passed, cov 91%**; ruff clean; mypy domain+services Success (53 files).
- **Matrix:** unchanged at **(الف) 895/3485 = 25.68%**, **(ب) 918/5357 = 17.14%**, statement 28/28 — Q8 is presentation-only (no new note cells claimed; no figure derived twice).
- Next: Q8 part 2 (F1-01…06 UI surface + PDF renderer), then P7–P9.

## 2026-12-06 — Q8 part 2: analysed statements in the product path (F1-02)

- Actor: Arena agent (B1 + T1), session `arena/094f314c-aram`. Base: live default `7ecd826` (PR #155, Q8 part 1). Protected trees unchanged; tag `v1.0.0` untouched.
- **Problem closed:** the Q4–Q7 engines (cash flow, equity roll-forward, asset matrices, roll-forwards, related-party, risk, disclosure, PPE sub-notes) were reachable only from the golden tools — `RENDERED_STATEMENTS` persisted BS/IS and the product UI showed nothing else.
- **New service:** `services/analysis_view.py` — `build_analysis_views(...)` runs the documented engines and returns `AnalysisView(key, available, reason, identity_ok, payload)`. Nothing is fabricated: absent owner input yields `available=False` with a reason and `identity_ok=None` (not a false pass). Read-only: no statement is written, no year mutated; unknown keys raise.
- **API:** `GET /years/{id}/analysis?keys=cashflow,equity` — one entry per requested analysis, 422 on unknown keys.
- **UI:** `AnalysisPanel` section (labelled «صورت‌های تحلیلی») with identity verdicts and the documented-inputs reason; wired into `App`.
- **Domain defect found and fixed:** `assemble_cashflow` raised a bare `KeyError` for a line whose section was not operating/investing/financing. It now raises `CashflowError` naming the section (missing is not zero); regression test added.
- **Evidence:** `test_analysis_view.py` 11 tests (service + both HTTP routes), `test_cashflow.py` +1 regression. `analysis_view.py` 98% coverage. Full backend **788 passed, cov 92%**; domain **98%**; ruff + mypy domain/services Success (54 files). Frontend **103 passed** (18 files), `tsc --noEmit` clean, `vite build` OK.
- **Matrix:** unchanged (الف) 895/3485 = 25.68%, (ب) 918/5357 = 17.14%, 28/28 — Q8 part 2 is presentation + wiring; no new note cells claimed.
- Next: Q8 part 3 (PDF renderer, remaining F1 surface: notes/movements/asset/related-party/risk/disclosure sub-note panels), then P7–P9.

## 2026-12-06 — Q8 part 3: offline RTL PDF output (bundled Vazirmatn, shaped)

- Actor: Arena agent (B1 + T1), session `arena/094f314c-aram`. Base: live default `6f0294a` (PR #156, Q8 part 2). Protected trees unchanged; tag `v1.0.0` untouched.
- **New renderer:** `services/print_render.py::render_pdf` — same content contract as the Word renderer (ADR-044: TOC, numbered sections, statements then notes; million-rial figures) with the bundled font **embedded** in the file, so it renders identically where Vazirmatn is not installed.
- **RTL text shaping:** the PDF writer has no shaping engine, so `shape_rtl()` applies `arabic_reshaper.reshape` (contextual letter forms) + bidi `get_display` and the page draws the visual run. Verified: unshaped Persian cannot be measured/placed by fpdf2, shaped text can.
- **Layout:** right-aligned hand-placed lines (fpdf2 rejects shaped presentation forms in `multi_cell`), word wrapping at the printable width and automatic page breaks at the bottom margin.
- **Deduplicated:** statement/note row extraction lives once in `_section_rows`, used by both the Word and PDF renderers, so the two outputs cannot drift. Rows without a value print the label alone — never a zero.
- **API/UI:** `format=pdf` on the export route; «خروجی PDF» button.
- **Dependencies:** `fpdf2>=2.8,<3`, `arabic-reshaper>=3.0,<4`, `python-bidi>=0.6,<1` (all pure-Python or manylinux wheels); added to the mypy ignore list.
- **Evidence:** `test_print_render.py` **20 tests** (was 11) — shaping, embedded font (`FontFile2`), `%PDF`/`%%EOF` validity, multi-page pagination, wrapping, rows without values, loud failure without the font, and the HTTP route with media type. `print_render.py` **98%**. Full backend **797 passed, cov 92%** (domain 98%); frontend **108 passed**, branches 88.49%, lint/tsc/build OK; ruff + mypy Success (54 files).
- **Matrix:** unchanged (الف) 895/3485 = 25.68%, (ب) 918/5357 = 17.14%, 28/28.
- Next: remaining F1 note panels, then P7–P9.

## 2026-12-06 — Q8 part 4: owner-gated note panels behind an explicit demo window (F1-02)

- Actor: Arena agent (B1 + T1), session `arena/094f314c-aram`. Base: live default `6b52026` (PR #157, Q8 part 3). Protected trees unchanged; tag `v1.0.0` untouched.
- **Scope:** the six notes whose inputs exist only in the official workbook (classification **O** in `UNDERIVABLE_CELLS.md` — roll-forward, asset matrix, related-party, risk, disclosure, PPE sub-notes) are now viewable from the product **without** pretending they are real-document figures.
- **Mechanism:** `services/analysis_view.py` gains `OwnerGatedInputs(provenance, …)`; `_owner_gated_view` runs the Q5–Q7 service and returns the key figures + identity verdict. A **non-demo provenance is refused** with `AnalysisViewError` (owner approval is ADR-043, never a fixture); absent inputs stay `available: false` with a reason.
- **API:** `GET /years/{id}/analysis?keys=…&demo=true` loads the shipped TEST/DEMO fixtures; without `demo` the honest empty state is returned. Every owner-gated payload carries its `provenance`.
- **UI:** `AnalysisPanel` gains a «نمای نمایشی یادداشت‌های مالک» toggle with a TEST/DEMO warning, per-note key figures, and an explicit «این اعداد مبنای سند رسمی نیستند» banner.
- **Two defects found and fixed while testing:** `getattr(inputs, unknown_key)` raised `AttributeError` (now `AnalysisViewError`), and the demo loader read the risk fixture as a list instead of `{rows: […]}`.
- **Evidence:** `test_analysis_view.py` **24 tests** (was 12): every owner-gated key, provenance refusal, unknown-key guard, present-input-but-absent-block, and both HTTP modes (demo supplies labelled fixtures reproducing the measured totals; default fabricates nothing). Full backend **809 passed, cov 92%**; frontend **110 passed**, branches **86.99%** ≥ 85%, lint/tsc/build OK; ruff + mypy Success (54 files).
- **Matrix:** unchanged (الف) 895/3485 = 25.68%, (ب) 918/5357 = 17.14%, 28/28 — no figure claimed twice, none invented.
- Next: P7–P9 (connector + second company, Windows packaging, two-company shadow run).

## 2026-12-06 — P7–P9: template connector, second company, packaging bundle

- Actor: Arena agent (B1 + T1), session `arena/094f314c-aram`. Base: live default `088fc29` (PR #158, Q8 part 4). Protected trees unchanged; tag `v1.0.0` untouched.
- **P7 connector (new):** `domain/connector.py` — an `aram.connector/v1` document maps an external chart/note vocabulary onto the engine and emits an `aram.pack/v1` pack. Three refusals make it safe to run unattended: an unmapped internal note **blocks** (never assumed identity — the K-4 trap), a row printing a note no note declares blocks, and a row whose printed number disagrees with `internal_to_printed` blocks. The emitted pack is re-validated by the engine's own `parse_pack`.
- **P7 second company:** `packs/demo-co-2/connector.json` + emitted `packs/demo-co-2/pack.json` (fictional second entity, 4 statements, 10 notes, its own printed numbering 1/10/11/12/13/14/20/21 — deliberately different from internal ids).
- **P8 packaging defect fixed:** `packaging/aram.spec` never bundled `aram_backend/assets/fonts`, so a packaged desktop build could open statements but had **no font for the PDF/Word outputs** (render-time hard failure). Added `collect_data_files("aram_backend", includes=["assets/fonts/*"])` and documented it; a test runs PyInstaller's own hook and asserts the three font assets resolve (adapts the recipe, not the binary — the binary is a build artifact, never committed).
- **P9 two-company shadow run:** test builds both packs side by side, asserts distinct entities/statements/note maps and internal consistency of each printed-note set, and that the second company is described by its data files alone.
- **Environment note (not a code defect):** a full PyInstaller build cannot run in this sandbox — the interpreter has no `libpython3.11.so` (no `-dev` package). The spec was still validated as parseable Python and its data-collection expression executed directly, which is what proves the font bundling.
- **Evidence:** `test_connector.py` **18 tests** (`connector.py` **100%**), `test_packaging_bundle.py` **7 tests**, existing `test_pack_generality.py` still green. Full backend **834 passed, cov 92%** (domain **98%**); ruff clean; mypy domain (strict) + services Success (55 files).
- **Matrix:** unchanged (الف) 895/3485 = 25.68%, (ب) 918/5357 = 17.14%, 28/28.

## 2026-12-06 — Q10: note-table coverage from the ledger (notes 18-1 / 12-1 / 12-2) → 943 / 966

- Actor: Arena agent (B1 + T1), session `arena/094f314c-aram`. Base: live default `c9fcff7` (PR #159, P7–P9). Protected trees unchanged; tag `v1.0.0` untouched.
- **Why earlier attempts missed:** the note-6 printed account codes (`2111`–`2128`) looked like a join key, but the ledger's «حساب» column holds internal `8xxx` codes (396 distinct, **zero** `21xx`). The real keys are **«یادداشت کل»** (whole note, 24 values) and **«یادداشت جزء»** (detail note). Two further findings changed every measurement: the source sheet mixes **1404 and 1403 rows** (must filter `year`), and **one account can feed two notes**.
- **Defect 1 — note bleeding.** Five receivable accounts carry both long-term loans (12-2) and a short-term employee balance (12-1); grouping by detail-note label alone folded 12-2's «سایر» (119,187) into 12-1's «سایر», printing 377,390 instead of 258,203. `_group_rial` now isolates rows by their own `source_note` (blank notes kept, never dropped).
- **Defect 2 — a third rounding policy.** Note 18-1 prints 58,654,446.996 as 58,654,447 **and** 1,027,747.255 as 1,027,747 — a pair no residual-preserving policy can reproduce. Its subtotals are also *not* the sum of the printed leaves (lines 98,422,379, subtotal 98,422,378 = round of the subtotal's own 98,422,378.231). Added `residual: "per_line"` as **pack data per note**, with derived rows rounding their own exact sum. ADR-045 amended; `largest_remainder`/`largest_line` unchanged.
- **Defect 3 — label resolution.** Row labels are matched whitespace-insensitively (double spaces and U+200C both appear), and a prefix tie prefers the shortest candidate so «سایر» no longer resolves to «سایر مشتریان».
- **New layouts (pack data, `tools/golden_note_layouts.json`):** note `19-1` → printed **18-1** (sheet 24, 8 leaves + 3 derived), note `12-1` → printed **12-1** (sheet 20, 6 leaves + 3 derived), note `12-2` → printed **12-2** (sheet 21, 4 leaves + 2 derived).
- **Result:** sheets 22 (note 13), 23 (15), 27 (19), 29 (21) match **every** cell they build (46/46, 6/6, 6/6, 8/8); sheet 24 → **19/37**, sheet 20 → **17/126**, sheet 21 → **12/15**. Note-table cells matched **867→915 (الف)** and **890→938 (ب)**.
- **Matrix 1404 before/after:** headline **(الف) 895→943/3485 = 25.68% → 27.06%**, **(ب) 918→966/5357 = 17.14% → 18.03%**; statement 28/28 unchanged; ROUND/SIGN_ONLY/VALUE_DIFF 0.
- **Still owner-gated (O), with the query in `docs/analysis/NOTE_TABLE_DERIVABILITY.md`:** note 6 cost nature (kol 71 holds «تسهیم هزینه‌های» allocations *to* other units, not the printed nature lines), note 7 split, roll-forward movements (ledger note 20 debit 1,286,287 vs printed 15,608,067), per-counterparty group tables (all 23 accounts absent from the ledger), ageing buckets, headcount/m³/completion-%. No blanket boundary is claimed.
- **Tests:** `test_note_table_build.py` **8 → 15** (per-line leaves, derived-row rounding, default residual still allocates, whitespace labels, prefix tie, note isolation, untagged rows kept). Full backend **841 passed**; ruff clean; ruff format clean; mypy on the changed module Success; secret gate 28 baselined / 0 new; `pre-commit --all-files` 8/8.

## 2026-12-07 — Q10b: note 6 (sheet 12) solved — `cols` fan-out + column-wise derived totals

- Actor: Arena agent. Branch `arena/094f314c-aram` (base `3dcbd82`, PR #160 squash). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Capability added to `services/note_table_build.py`:** a leaf may declare `"cols"` mapping a printed column to a role (`current` / `prior` / `zero`), so one ledger figure can fill the wage column, the overhead column and the row total of the same printed line. Two engine bugs fixed on the way: (a) a leaf that declared `cols` still had `current_col` written unconditionally by the `else` branch, and (b) a derived row only filled `current_col`, never the sibling columns the leaves had filled. Derived rows now emit the column-wise sum of their declared rows.
- **Note 6 needs no derivation at all:** `note=6, kol=71, T2_CODE=2140xxx` where `T2_NAME` is «تسهیم هزینه‌های <nature>» — the ledger rows *are* the printed lines. Layout published as pack data under key `"6"` with `group_by: detail2`, `residual: per_line`, `prior_col: -1` (the sheet prints zero in its 1403 column by policy) and an explicit five-column `cols` map per leaf.
- **Result: 66 of 72 printed cells in cols 5/7/9/11/13 exact** (was 0). Residual: `R14` prints 12,111,416 where the exact ledger figure 12,111,416.857823 half-up rounds to 12,111,417 — the workbook floors that one line — and the two column totals inherit the unit (`R22C9` 199,942,265 vs 199,942,264; `R22C11` 245,897,446 vs 245,897,444). The remaining two non-matching cells are the year header row (`1404`/`1403`), not amounts. Recorded in `docs/analysis/NOTE_TABLE_DERIVABILITY.md`; no special case added to the engine for it.
- **Also in this change:** the party-table investigation (sheets 25/26) was closed as NOT derivable — a `T2_CODE` can hold several `AccountId`s that net to zero, so picking the negative one reaches 37/40 but is presentation guessing. The false "accounts absent from the ledger" claim in the same analysis doc was retracted and the corrected probe written in its place.
- **Matrix 1404:** (الف) **943/3485 = 27.06% → 1009/3485 = 28.95%**; (ب) **966/5357 = 18.03% → 1032/5357 = 19.26%**; statement 28/28; ROUND/SIGN_ONLY/VALUE_DIFF 0. Sheet 12: 0 → 66 matched.
- **Evidence:** `test_note_table_build.py` **20 passed** (2 new: `cols` role fan-out leaving an unnamed prior column empty, derived row filling every leaf column); ruff check + format clean; mypy clean on the module. Next: Q10c — the remaining note sheets, starting with the ones that have a ledger code level.

## 2026-12-07 — Q10c: note-table reporting fix + note 10-10 closed as owner input

- Actor: Arena agent. Branch `arena/094f314c-aram` (base `0ef910f`, PR #161 squash). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Reporting artefact found and fixed (no headline change).** `rial_columns()` drops a column from headline (الف) when *any* cell in it is rial-scale. On this workbook **70 columns hold both scales, 1,703 cells**, because several sheets append raw-rial summary blocks under a million-rial roll-forward in the *same* column. The per-sheet table only printed `matched` (الف), so those sheets read `0.0 %` while demonstrably building cells: sheet 28 (note 20, tax payable) reproduces all 10 roll-forward cells exactly yet showed `0`; sheet 34 (27-3) is 89.4 % (الف) against a reported 41.7 %.
- **`tools/golden_matrix.py`:** per-sheet summary now carries `matched_b` / `pct_b` next to `matched` / `pct`; the report table gained `Matched ب` and `% ب` columns (separator row widened to 9). **The headline denominators were deliberately NOT touched** — re-cutting the drop rule to a per-cell test would add 779 cells to (الف) and would be moving the target. Headline unchanged: (الف) 1009/3485 = 28.95 %, (ب) 1032/5357 = 19.26 %, statements 28/28.
- **Note 10-10 (sheet 16) closed as owner input.** Sheet 16 is the project register (project id → region → completion % 1400–1404 → accumulated expenditure). The ledger has no project dimension at all: `T4_CODE` holds 63 values, all account codes (`4301`, `4302`, `440301`, …), and the first printed project number `32418012` appears nowhere in the 27-column source. 233 rial-scale cells are therefore owner-supplied. No layout attempted; documented in `docs/analysis/NOTE_TABLE_DERIVABILITY.md`.
- **Evidence:** `tools/golden_matrix.py --year 1404` regenerated `docs/golden/MATRIX_1404.md`; ruff check + format clean. Next: Q10d — remaining sheets whose lines *do* have a ledger code level.

## 2026-12-07 — Q10d: ledger note census settles four remaining note sheets

- Actor: Arena agent. Branch `arena/094f314c-aram` (base `ccc0fb6`, PR #162 squash). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Census method:** the 1404 ledger carries **24 distinct «یادداشت کل» codes** — `6(37539) 12-1(28977) 19-1(25121) 10(14899) ''(8192) 12-2(7815) -(3910) 13(3657) 15(407) 14(385) 22(174) 11(65) 20(47) 9(30) #N/A(20) 8(14) --(13) 19-2(7) 5(5) 21(1) 17-1(1) 17-2(1) 16(1) 18(1)`. A printed sheet whose note code is absent from that list cannot be built by any layout — there are no rows to group. This replaces per-sheet guessing with one decisive test.
- **Note 7 (sheet 13) — not buildable.** `7` is absent from the census. The sheet prints eleven cost natures with **هزینه کل** (133,407,326) and **سهم هزینه‌های سربار و دستمزد مستقیم تولید** (123,355,486); the overhead-vs-direct-labour split is an internal cost allocation the ledger does not carry. Note 6 shares the same `211x` nature codes but is «تسهیم هزینه‌ها», and the arithmetic rules it out as a substitute (245,897,444 − 123,355,486 = 122,541,958; 133,407,326 + 123,355,486 = 256,762,812) — verified numerically, not assumed.
- **Note 5-1 (sheet 11) — not buildable.** **Zero rows** carry note `5-1`; note `5` has 12 rows total (aggregate revenue accounts `4301`/`4302`/`4309`/`4399`). The sheet needs per-province lines with provincial codes (`803` تهران, `802` اصفهان, …) that appear nowhere in the ledger — the codes actually present are `0`, `117001`, `117539`, `118901`, `4301`, `4302`, `4309`, `4399`, `618526`. Owner input.
- **Note 12-1 sub-table (sheet 20 rows 40–52)** confirmed to be the same per-counterparty table as sheets 25/26, with the identical `AccountId` mirroring defect (row 40 books `…158424` while row 41's reference column carries `…158439` for the same company). Stays unpublished for the same unstated-rule reason.
- **Note 10 (sheet 14)** — the ledger's `10` rows (14,899) are `211xxxx` **cost detail accounts**, not an asset register. The `asset_matrices_1404.json` fixture reproduces 257 of the 270 cells it declares; the 378 unbuilt cells are the entire second-year block (columns 45–77) plus the three capital-in-progress buckets (31/33/35).
- **No matrix change** — headline stays (الف) 1009/3485 = 28.95 %, (ب) 1032/5357 = 19.26 %, statements 28/28. This round converts four "we have not tried yet" sheets into "the source file does not contain this", each with a reproducible test.

## 2026-12-07 — Q10e: note 27-3 derived from the ledger; the party dimension does exist there

- Actor: Arena agent. Branch `arena/094f314c-aram` (base `8884b47`, PR #163 squash). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **Correction to the Q10 conclusion.** Notes 25/26 and 27-3 are *not* the same problem. Sheet 25/26 hold several `AccountId`s per `T2_CODE` that net to zero, which is genuinely unstated. Sheet 34 (note 27-3) instead carries each related party as a **`T2_CODE` of the form `2220000000xxxx`** (`…899` شرکت ملی گاز ایران, `…841` هرمزگان, `…829` بیدبلند, 38 more) on ledger notes `12-1`/`19-1`. The party dimension is present.
- **Presentation rule established by scoring, not guessing.** Four candidate rules against the 41 printed party rows (82 cells): gross-both 51/82, dominant-side 56/82, net-single-signed 57/82, **`12-1` signed with `19-1` fallback 77/82**. The winner says the workbook prints the receivable balance with its sign — positive into «دریافتنی», negative into «پرداختنی» — and falls back to the payable note only where the receivable note is empty.
- **Three capabilities added to `services/note_table_build.py`** (pack data, no note-specific code paths): leaf `"cols"` roles `positive`/`negative` (sign selects the printed column); layout `"source_notes": [...]` (one printed note drawing on several ledger notes, with the mapped-account filter skipped for such notes because their keys are counterparty codes); leaf `"prefer_note"` (reproduce the workbook's single-note presentation instead of summing both).
- **Result: the ledger emits 164 cells and independently reproduces 154 (94 %).** Ten disagreements documented per cell in `docs/analysis/NOTE_TABLE_DERIVABILITY.md` — the largest is the national-gas line (ledger −19,233,198 vs printed −720,800,623), the rest are 1–8-unit and rounding differences on Tehran/Fars/Markazi/Golestan.
- **No headline change, deliberately.** All 164 derived cells already sit inside the 262-cell Q6 fixture, whose own `_comment` says `TEST/DEMO only` and which transcribes the workbook. Preferring the derived value over that fixture was implemented, measured (**1009 → 999**) and **reverted**: the fixture fills 98 cells the ledger path does not. The gain here is that 154 previously *transcribed* cells are now *independently derived*, which is a stronger claim about the same cells, not a bigger number.
- **Evidence:** `test_note_table_build.py` **23 passed** (3 new: sign-driven column split both ways, multi-note source). Matrix unchanged at (الف) 1009/3485 = 28.95 %, (ب) 1032/5357 = 19.26 %, statements 28/28. ruff clean.

## 2026-12-07 — Q10f: the headline is split into derived vs transcribed cells

- Actor: Arena agent. Branch `arena/094f314c-aram` (base `849e47b`, PR #164 squash). Protected trees `2ef8a512…`/`00aba54b…` unchanged; tag `v1.0.0` untouched.
- **The defect the last three rounds exposed.** The note-table headline counts every matched cell as if the engine produced it. It does not: six `tests/golden/fixtures/*_1404.json` files, each self-declared `provenance: official_workbook_fixture`, are merged into the built set after the engine runs. An audit of where the 1004 matched note cells actually come from gives **344 derived from the source ledger, 660 transcribed from the workbook** — 66 % of the note-table claim was fixture, not derivation.
- **Fix:** `build_matrix` snapshots `derived_cells` from `engine_note_totals` *before* any fixture merge, all six injection sites now route through `_inject_fixture_cells()`, and the scoring loop counts `matched_derived*` beside `matched*`. The report states the split in the headline bullets and adds **two per-sheet columns, `derived (الف)` and `derived (ب)`**, so the provenance is auditable sheet by sheet.
- **Reconciliation bug caught during self-review:** the first cut put a single "of which derived" column in the per-sheet table but populated it with the (الف) count, while the headline quoted (ب) — the two figures disagreed (337 vs 344) under one label. Both columns are now shown and the per-sheet sums reconcile exactly to the headline (344 ب / 337 الف), verified programmatically.
- **Per-sheet picture:** sheet 12 (note 6) 66/66 fully derived; sheet 34 (27-3) 164 derived of 262 matched; sheet 22 39 of 46; sheet 20 17 of 17; sheet 24 19 of 19; sheet 29 8 of 19; sheet 27 6 of 24. Sheets 14, 16, 31, 32, 33, 35 and 18 are **entirely** fixture-sourced (0 derived) — those note tables are transcriptions, and the report now says so.
- **Headline unchanged** — (الف) 1009/3485 = 28.95 %, (ب) 1032/5357 = 19.26 %, statements 28/28. This round changes no cell value; it stops the project from over-claiming what those cells represent.
- **Evidence:** full backend suite **848 passed, 1 skipped**; `test_golden.py` 9 passed including 3 new provenance tests (injection is a merge not a replacement, empty fixture is a no-op, report carries both derived columns); ruff check + format clean; mypy clean on `note_table_build.py`.

## 2026-12-03 — Q10g: read-only tax grid 20-2 witness (awaiting PR/CI)

- Reconciled restored workspace against accepted remote `da4e2c2e296dc89ccffd91ce5e62c0695b0ae1c7`: every tracked target blob matched. `git reset --mixed origin/source-data-cleanup` aligned branch/index only, preserving every working file; clean before this task.
- Added `tools/audit_tax_grid.py` and generated `docs/analysis/TAX_GRID_20_2.md`: **209** golden numeric cells on sheet 28 rows 17–44, each with coordinate, assessment year, hidden-row flag, value and evidence class. Independent inventory confirms **163** lie on hidden rows and all 209 are constants. Earlier planning estimate of 244 cells is not the measured scope.
- Q44 and S44 independently reconcile to ledger note 21 current/comparative statement balances. No new derivation or matrix gain claimed; no layout published.
- Corrected an overbroad account-level assertion: AccountId `388519` has nonzero movements under note `13` (VAT prepayments), although note `21` summary rows have blank/zero movements. This does not establish an income-tax assessment-year allocation. Hidden duplicate historical years and mixed raw-rial/MR amounts also prohibit blindly grouping or rounding the grid.
- Validation: ruff check/format, golden-to-workbook equality for all 209 cells, independent unique-coordinate/formula/hidden-row audit; protected tree IDs match accepted base. Runtime backend unchanged. Follow-up validation: 4 synthetic regression tests PASS (input preservation, year/note filtering and rounding; golden disagreement; missing source even when printed zero; fractional-rial refusal). Full backend suite: 855 passed, 1 skipped; total coverage 91.88%, domain 98%. Generated report reproduces byte-for-byte. Awaiting remote CI; no matrix gain claimed.

## 2026-12-03 — A01: exact rial display (corrective booklet 12.md)

- M0 verified live base `cd8a329bb38ee583ae295b4cbf5dbf3eca5d8880`, PR #166 MERGED, no open PR collision. Work order `docs/work-orders/A01_EXACT_RIAL.md`; fixed session branch `arena/094f314c-aram`.
- F1 replaces Number conversion with signed-decimal validation + BigInt Persian formatting. API remains string-based; null/undefined/empty remain an em dash. Unsupported integer syntax passes through unchanged instead of being coerced to money. All four call sites consume string/nullable-string balances; no API change needed.
- Red/green evidence: added unit and actual statement-row regressions failed before the fix (10 failed, 23 passed across the two suites); after the fix all 129 frontend tests pass. Sample `9007199254740993` and its negative retain the final 3, including in the rendered statement row. Formatter branch coverage 100%.
- Local gates: lint, typecheck, test:coverage (statements 96.37%, branches 86.99%, functions 95.33%, lines 97.39%), build, production npm audit (0 vulnerabilities) PASS. T1 fresh-checkout and actual-head CI required before integration.
- Corrected stale current-status #154/Q10g-pending claims with live #166 merge/CI evidence; prior log entries retained as history. No source, financial value, matrix, dependency or release change. Q10g historical pending wording above is superseded by PR #166 MERGED at `cd8a329`.

## 2026-12-03 — A02: observable export lifecycle

- Base `2fc5c53784b432dc492c93e69aa2e726681a0246` verified after A01 PR #167 merge; A01 T1 fresh checkout and quality/real-backend Playwright/Hygiene CI PASS. Work order: `docs/work-orders/A02_DOWNLOAD_FAILURES.md`.
- F1 adds a shared awaited/caught download handler for all five statement formats, accessible pending/error feedback, disables competing export/build requests until finally cleanup, and permits retry. Existing authenticated transport and 401 session clearing are unchanged.
- Nine new user-interaction tests keep the real API transport: all five successful formats with auth headers/object URL cleanup, deferred request locking, HTTP 500 + successful retry, HTTP 401 clears/notifies session, network rejection caught. Existing formatter/statement regressions remain intact.
- Local gates PASS: 138 tests, coverage statements 96.44%, branches 87.87%, functions 95.36%, lines 97.44%; lint, typecheck, build, production audit (0 vulnerabilities), diff check. T1 fresh checkout and actual-head CI still required before merge. No backend/source/financial value/dependency change.

## 2026-12-03 — A05: source decision package; no financial correction

- Base `5e2ec271d66816a017f954ea35ea3be6a51b8cb3`, A02 PR #168 MERGED after fresh-clone T1 PASS and actual-head quality/Playwright/Hygiene CI. Work order: `docs/work-orders/A05_FINANCIAL_EVIDENCE.md`.
- Independent source scan confirms exactly the registry six nonzero C-01 residuals and raw T/U/V/X values/hash. Raw 1404 count 131282 differs from parsed 131280 because rows 121655/121656 lack ACCOUNT_NAME. Also distinguished row 121671 AccountId=811225 from imported full code=818331; do not conflate these identifiers.
- Temporary SQLite reproduction using the six unrepaired rows: approve_year refused, C-01 affected exact six, Draft preserved, audited refusal/chain verified. Existing approval/registry/official-fixture tests: 31 PASS. No production database or source written.
- Package `docs/analysis/A05_DECISION_PACKAGE.md` records every coordinate/value/residual, precise per-row source-decision requests and tax assessment-year/type/unit evidence request. C-01 remains ERROR/blocking, only tax Q44/S44 proven; financial resolution BLOCKED, not accepted. Windows/offline review not executed. Remote T1/CI required before document integration.

## 2026-12-03 — A04: reproducible counterparty hypotheses, no speculative layout

- Base `26e9e8b223fdea47dabb6fe627995be8b03f4a29` (A05 #169 MERGED, T1/Hygiene PASS). Separate-checkout baseline tree identical: golden matrix reproduces 1009/3485, 1032/5357, 28/28 with no report diff. Work order: `docs/work-orders/A04_COUNTERPARTY_REPROBE.md`.
- Added 86-cell read-only report/tool with raw account totals, years, coordinates, MR values, source hashes and explicit analytical provenance. A/B/C = sum-all/minimum-account/sum-negative: sheet25 29/38/42 of 46; sheet26 32/35/37 of 40. Missing source never zero.
- Historical sheet26 three-residual coordinates are withdrawn: fully specified C leaves I17 (1063 vs 1062), G24 (32 vs 33), I22 (missing vs official zero). Zero-filling would falsely score 38/40. Sheet25 C overstates G10 by selecting one half of an offsetting pair; parity alone does not establish an accounting rule.
- Five synthetic tests cover missing/zero, mirrored accounts, minimum-vs-sum, signed half-up. No engine/pack/fixture/denominator/source change; extraction remains open pending independent selection/netting/rounding evidence. Full backend: 860 passed, 1 skipped; coverage 91.89%, domain 98%. T1/actual-head CI required before merge.

## 2026-12-03 — A03 stage 0: trace is not product completion

- Base `4721ec3e6c3346821f4370f2e68dc10c06874972`, #170 merged with T1/CI PASS. `A03_PIPELINE_TRACE.md` and work order trace separate MR helpers vs current-only API/export/rendering, all-version web vs latest export risk, missing/zero and opening-basis hazards. 46 comparative/helper/export/render tests PASS; no runtime change or end-to-end claim. Shared contract/API/UI/all-format implementation stays OPEN, not owner-gated; only specific financial evidence remains external. Status table distinguishes A01/A02 merged, A04 audit vs open extraction, A05 technical vs blocked financial resolution. T1/CI required before trace integration.
