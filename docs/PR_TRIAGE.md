# PR Triage (booklet 2 · الف‌6)

Disposition of every open PR against booklets 1 + 2. Three verdicts only:

- **ADOPT** — aligned with the booklets **and** has tests; cherry-pick the useful,
  tested code into a new small focused PR (≤ ~1,500 lines, booklet 2 الف‌5). The
  original PR is **not** merged as-is.
- **SUPERSEDED** — replaced by merged work (PR #96, head `46253c9`) or by the
  booklet-2 architecture/roadmap; close.
- **CLOSE** — NO-GO or otherwise not acceptable; close. **No NO-GO PR is ever merged.**

Evidence base: live `gh pr list/view` on 2026-12-03; accepted head
`46253c94405abd065dfc5e8cf080b295cb83cde4`. PR #83–#87 do not exist (already closed).

> Execution note (§14 conservative default): this file **records** the verdicts
> required by الف‌6. Bulk-closing ~50 PRs is an irreversible action; the closes for
> SUPERSEDED/CLOSE verdicts are recommended here and are executed by the
> owner/independent reviewer after this triage is accepted (or on explicit request).
> ADOPT items are cherry-picked into the named C-phase PRs, never merged from the
> source PR. The author merges nothing (§19 / booklet 2 §16).

## Named backlog #81–#92 (owner-specified)

| PR | Title (short) | Evidence | Verdict | Target / rationale |
|---|---|---|---|---|
| #81 | read-only mapping source parser | +931/−1, 11 files; tests: `test_mapping_matcher`, `test_mapping_parser_limits`, `test_mapping_precision`, `test_mapping_source_parser` | **ADOPT** | Cherry-pick `mapping_matcher.py` + `mapping_source_parser.py` + tests into **C6** (MappingPack suggestions, ب‌8) / **C4** (adapter parsing). Drop the extra analytical docs (§0.5); ignore the Windows-pilot test touch. |
| #82 | Gate 3 — FINAL NO-GO | +1903/−1, 22 files; title **NO-GO**; > 1,500 lines | **CLOSE** | NO-GO; superseded by merged phases 0–9 + booklet-2 architecture. Never merge. |
| #88 | isolated local hardening (NO-GO) | +914/−48, 34 files; title **NO-GO** | **CLOSE** | NO-GO. Hardening re-implemented cleanly in **C8** (ب‌10) rather than cherry-picking a NO-GO candidate. |
| #89 | Argon2id + DPAPI vault + recovery (partial, NO-GO) | +757/−24, 15 files; tests: `test_password_security`, `test_windows_credential_vault`, `test_credential_recovery`, `test_local_auth`, `test_auth_api`; title **NO-GO / partial** | **ADOPT** | Strongly aligned with **C8** (Argon2id, B1) + ب‌10 (DPAPI vault, credential recovery). Cherry-pick tested logic into focused C8 security PRs with a dependency ADR (argon2-cffi). Do **not** merge #89 (NO-GO/partial). |
| #90 | docs: reconcile FS 1402–1404 | +1691/−102, 9 files; **no tests**; re-adds root `NOTE_CATALOG.md`/`NOTE_TO_SHEET_MATRIX.md` (archived in B0) | **SUPERSEDED** | Doc-heavy; conflicts with §0.5 and re-introduces archived catalogs. Reconciliation evidence is **re-derived with proof** into `docs/discrepancies.json` in **C3/B8** (not copied from unverified docs). Close. |
| #91 | docs: mandatory master control plan | +3071/−3, 13 files; **no tests**; 3,071-line new plan | **SUPERSEDED** | Governance is now booklet 1 + 2 + `AGENTS.md` + `ACCEPTANCE_POLICY.md` + `PROJECT_STATUS.md`. A new master plan conflicts with §0.5 lightweight process. Close. |
| #92 | fail closed on malformed Unicode passwords | +123/−5, 6 files; test: `test_password_security` | **ADOPT** | Small, focused, aligned with **C8** (B1 security). Cherry-pick `password_security.py` + test into the C8 password PR (folds into #89's Argon2id work). |

## Older backlog #22–#80 (pre-PR #96 candidates)

All are draft candidates from 2026-10-23…31 built on the **old** Gate-3 / Windows-
native-pilot / five-statement-CLI architecture. They predate the merged persistent
core (PR #96) and the booklet-2 connector/pack architecture. Per §14 (conservative
default) and الف‌6 (aligned **and** tested), reusable domain logic is **re-derived and
verified on the new model** in C1–C3 (golden + dual-path + metamorphic), not blindly
cherry-picked from old-architecture code. Verdict for the group: **SUPERSEDED — close.**

| PRs | Subject cluster | Verdict | Note |
|---|---|---|---|
| #62, #63, #64, #65, #66 | BS/IS/TB/EQ/CF explicit-policy candidates | SUPERSEDED | Re-derive on persistent model in **C3** (four statements + C-01..C-15). Reference for formula/sign logic only. |
| #67, #68, #69, #70 | cross-statement controls / multistatement mapping / pipeline | SUPERSEDED | Controls re-derived in **C3**; mapping in **C2/C6**; pipeline replaced by connector+snapshot (**C4**). |
| #71, #72, #73 | five-statement CLI / manifest schema / referential integrity | SUPERSEDED | CLI pipeline replaced by API+engine on snapshots (**C4/C7**). |
| #74 | CI Node24 actions migration | SUPERSEDED | CI gates already merged (ADR-017); revisit in **C9/B9** if needed. |
| #75, #76, #77, #78, #79, #80 | Windows native pilot / demo / drill-down / background search | SUPERSEDED | Old Windows-pilot path; packaging re-done on new model in **C9**; drill-down already merged (ADR-018). |
| #59 | native Windows pilot shell + EXE candidate | SUPERSEDED | Replaced by desktop entrypoint (ADR-024) + **C9**. |
| #50, #51, #52, #53, #54, #55, #56, #57 | Gate-3 mapping batch/auth/draft-staging | SUPERSEDED | Mapping/auth merged (phases 2–3, 7) + **C2/C8**; old RS256/grant model not adopted. |
| #45, #46, #47 | stale-note / hidden-XLSX / coverage-target guards | SUPERSEDED | Import hardening re-derived in **C4/B5** with destructive tests. |
| #44, #34, #33 | roadmap dashboard / governance 5+1+3 / Peyvast docs | SUPERSEDED | Governance = booklets 1+2; connector architecture = booklet 2 ب‌2..ب‌6 (ADR-027). |
| #35, #32 | same-flush fiscal lock / year isolation | SUPERSEDED | Equivalent immutability/isolation merged (D-07, ADR-016). |
| #26, #27, #28, #29, #30, #31 | Gate-3 mapping core/exchange/coverage/carry-forward/review; connector ADR | SUPERSEDED | Mapping merged (phase 2–3) + **C2/C6**; #29 connector-reservation realized by booklet 2 (its "ADR-012" number also collides with merged ADR-012 money). |
| #22, #23, #24, #25 | repo hygiene / CI audit / diagnostics / explicit migrations | SUPERSEDED | Merged: README/status, CI audit (ADR-017), diagnostics, Alembic migrations. |

## Active PR (not triaged)

- **#97** — this branch's open PR; re-scoped to **C0 course correction** (booklet
  references + browser-edition removal + this triage + process rules). It is the
  vehicle for C0, not a backlog candidate.

## Summary

- **ADOPT (cherry-pick into focused C-phase PRs):** #81 → C6/C4; #89 → C8; #92 → C8.
- **CLOSE (NO-GO):** #82, #88.
- **SUPERSEDED (close):** #90, #91, and the entire #22–#80 backlog.
- No NO-GO PR is merged. No PR is merged by the author. Closes executed after triage acceptance.
