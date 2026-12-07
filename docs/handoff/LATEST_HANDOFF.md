# Aram — Latest Handoff Prompt

> Durable accepted-state record with persistent role assignments and recovery workflow.
> GitHub remote evidence remains authoritative. Always fetch the live branch head and open PRs before acting; recorded SHAs are verified events, not perpetual current-head claims.
> Handoff cadence: refreshed at the end of each B-category (B0…B12) and on governance change, not after every commit (booklet §0.5; ADR-026).

## Active five-phase handoff

The [five-phase completion booklet](../booklet/ARAM_COMPLETION_FIVE_PHASES.fa.md) is the active M0 work order. Fetch the live default branch and PRs, then use the checkpoint in the status/log and active PR. At plan preparation, #176 had merged at `69533c010688c0e9150917a0a15f7fdf53904238`; A01/A02 were done, A03a–d merged with financial/Windows acceptance open, A04 extraction open and A05 financial evidence blocked.

On "ادامه" or "continue", begin the first eligible phase task immediately after recovery. Keep review, gated integration and checkpointing inside the five roles plus M0. See [ADR-047](../adr/ADR-047-five-phase-continuous-delivery.md). The sections below preserve historical handoff context.

## Accepted repository state

- Repository: davoodmehraban89/Aram
- Canonical branch: `source-data-cleanup`
- **Live accepted head: `46253c94405abd065dfc5e8cf080b295cb83cde4`** — squash merge of [PR #96](https://github.com/davoodmehraban89/Aram/pull/96) at 2026-12-03T15:22:02Z (owner final acceptance). *(Superseded: the head has since advanced — PR #97 → `f2e6da5`, PR #98/R1 → `07a8ae0`, PR #100/R2 → `a8ba20c`, PR #101/R3 → `0578ea5`, PR #99 (tooling + ADR-033 governance) → `70a0110` and PR #114 (root README agent entry) → `3c7638d`, squash merges under owner delegation; verify live.)*
- **Release tag `v1.0.0`** → `46253c94405abd065dfc5e8cf080b295cb83cde4` (owner-authorized, pre-mission). Author does not tag (§19).
- Post-merge CI on accepted head: [Backend #47137691800](https://github.com/davoodmehraban89/Aram/actions/runs/47137691800) ✅, [Frontend #47137691857](https://github.com/davoodmehraban89/Aram/actions/runs/47137691857) ✅.
- Booklet Phases 0–9 are **VERIFIED_AND_MERGED** at this head (319 backend tests; see `PROJECT_STATUS.md`).
- Earlier accepted control events: PR #1/#4/#6/#8/#10/#12/#13/#15/#18/#19/#20/#21. Closed-unmerged PR #7/#9/#16/#17 contribute no accepted code (reference only).
- Authoritative work order: «کتابچهٔ اجرایی تکمیل Aram» v1.0 at `docs/booklet/BOOKLET_v1.0.md` (SHA-256 anchor in `docs/booklet/MANIFEST.json`, ADR-025).

## Active mission — booklet 2 course correction + C0…C10 roadmap

Booklet 2 v2.0 (`docs/booklet/BOOKLET_v2.0.md`, ADR-027) supersedes conflicting parts of booklet 1 and the B0…B12 framing; governing roadmap is **C0…C10** (see `PROJECT_STATUS.md`). One focused PR per phase task, ≤ ~1,500 changed lines excl. tests/generated data (الف‌5); PR body matches `git diff --stat` + real head (الف‌4). Executor only; independent reviewer separate; no "done" without evidence (§19). Ambiguities closed via booklet 2 §14 (OD-01..OD-14), never by querying the owner. `data/` + `samples/` read-only with before/after tree-hash evidence per PR. No merge, no tag, no runtime network, no company-specific code (§16).

- **C0 (this PR, IN_PROGRESS — re-scoped from B0):** الف‌1 browser-edition removal (ADR-028); الف‌2 persistent core verified main path; الف‌3 phase 0/1 + golden 1404 verified merged; الف‌4/5 PR honesty/size + generality + offline rules in AGENTS.md; الف‌6 `docs/PR_TRIAGE.md`; الف‌7 exit criteria; booklet 1+2 references + manifests. B0 deliverables (archive, status rewrite, discrepancy skeleton, ADR-025/026) retained as C0-compatible.
- **C0 addendum (owner appendix revision, 2026-12-03):** Databan catalog studied by owner (marketing, unverified; no agent site access); positioning = independent pluggable product + Host Integration API; **OD-09 revised pyodbc-first** (python-tds fallback); accepted elements mapped to C4–C9/C11; rejected scope binding (government systems, bank invoices, form builder/cartable, messenger bots for financial data); ADR-029; booklet 2 re-anchored with revision history in MANIFEST.json.
- **C1…C10 (+ optional C11):** NOT_IMPLEMENTED; see the phase table in `PROJECT_STATUS.md`. C10 = Shadow Run two companies + owner signature; C11 = optional AI assistant, OFF by default, never generates numbers (engine + approved CalculationRun lineage only). History rewrite / large-file migration BLOCKED absent owner directive (C9).

### C0 protected-data evidence

- `data/` tree `2ef8a512523f62f0cf84c5009f141be2f8a9cb5f`, `samples/` tree `00aba54b1dc30485ba9b164c8036a7b4bbe9020e` — unchanged before/after (C0 removes browser edition + docs/process only).
- Working branch `arena/094f314c-aram` aligned to accepted base `46253c9` via merge (no force-push). Browser edition recoverable from history @`46253c9`; `experiment/browser-edition` branch = owner action (Arena single-branch constraint, ADR-028).

## Durable role-based operating model

- Permanent source: `docs/handoff/MASTER_RECOVERY_PROMPT.md`
- Decision record: ADR-011 in `docs/DECISION_LOG.md`
- Introduced through: [PR #20](https://github.com/davoodmehraban89/Aram/pull/20)
- Davood is Project Owner and the accounting/product authority.
- ChatGPT chat is Operational Coordinator: recovery, task scoping, implementation prompts, first-pass review, and copy-ready handoffs.
- Implementation agent (Arena/Jules): exact-base focused implementation, tests, PR, and evidence; merges its own focused PR only under ADR-034 (T1 PASS + green CI on the real head; never tags).
- Independent reviewer / authorized maintainer: technical sequencing, remote evidence review, conflict resolution, acceptance decisions, and merges under owner delegation.
- GitHub is the evidence source of truth.
- Accounting ambiguity, material scope, protected-data changes, releases, destructive actions, credentials, and new external authority remain Davood escalation points.
- A repository mismatch pauses only the affected task without edits; it does not halt the project.

- **Five-role agent orchestration (ADR-033, 2026-12-04, owner directive):** M0 manager/architect/integrator coordinates A1 Analyst (no product code), B1 Backend Engineer, F1 Frontend Engineer, D1 DevOps/Release & Security Engineer, and T1 Independent Tester, who gates every deliverable (findings only, never fixes). Entry point: `docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md`, auto-discovered through the `AGENTS.md` pointer; per-role prompts: `docs/agent-orchestration/AGENT_PROMPTS.md`. A sole agent executes the roles sequentially with strict separation of duties (verification reproduces all evidence independently). A T1 verdict is verification evidence, not acceptance. **ADR-034 (2026-12-04, owner's standing directive):** integration is delegated to the executing agent — M0 merges the focused PR after T1 PASS + required CI green on the real head SHA (squash, explicit PR number, into `source-data-cleanup`); **tagging and releases remain owner actions**. Separation of duties is procedural and absolute: T1 re-derives all evidence independently.

## Governance and release reality

- GitHub remote evidence outranks this record and every agent report.
- The accepted branch is currently unprotected; explicit review discipline is mandatory.
- Tag `v1.0.0` exists on `46253c9` (owner pre-mission authorization); no further tagging without owner directive.
- Canonical financial XLSX/PDF and source data remain protected.
- Green CI on an unmerged PR is not acceptance evidence.
- Windows EXE not built; clean-machine install log + §14 UAT signature pending (Phase 9 release checklist, owner).

## Single next action

PR #99 (dev tooling gates + ADR-033 five-role orchestration governance) was **accepted under owner delegation to the author session** (2026-12-04, «خودت اینکاری که از من خواستی رو انجام بده») and squash-merged into `source-data-cleanup`; the self-review waiver and the full PASS evidence are recorded in `docs/PROJECT_LOG.md`. **This merge makes the orchestration mechanism live for all new Arena sessions**: checkout the canonical branch → `AGENTS.md` → `docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md`. **Booklet 2.1 R1–R6 are complete** (session `arena/094f314c-aram`, owner directive «کل کار رو بدون توقف تا انتها پیش ببر», integrated under ADR-034): R4 PR #117 → `bf25724` (Alembic-only production schema + backup restore, ADR-035), R5 PR #118 → `f8c8877` (`docs/c01_exceptions.json`, six C-01 rows UNAPPROVABLE), R6 PR #119 → `88fdefb` (pre-release proposal + C10 checklist). Retroactive T1 PASS verdicts on R2 (#100) and R3 (#101) are recorded on those PRs. **The program is now completed end-to-end** under the owner's "do everything" directive (perform every owner-check via T1, self-merge, leave nothing unfinished). Accepted head **`86fb4ee21d1d985363de16e93aa6616487a22cf0`**. Completed this session: D1 toolchain upgrade (PR #121 → `f732962`, ADR-036, npm audit 10→0); **all 12 Dependabot PRs #102–#113 dispositioned** (7 merged incl. #105 via #122, 5 closed superseded); F1 coverage 34%→98% / 100 tests (PR #123 → `1972cb4`, thresholds 95/85/90/95); T1 C10 Shadow Run on the one available company + R3/R5 forensic determinations (PR #124 → `86fb4ee`, `docs/forensics/T1_C10_SHADOW_RUN_AND_DETERMINATIONS.md`; full R4 pipeline incl. restore; R3 BS 16/16 / IS 1/6 / CF 0/6 and R5 C-01 = 6 rows independently reproduced; both are source-data/owner-decision items, not code defects); `scripts/uat_real_data.py` aligned to R4 + restore; **ADR-037** release-state decision. **Remaining items are owner publication/signature acts only — no agent code work pending:** (1) publish `v1.0.0` as pre-release; (2) create `experiment/browser-edition` @ `46253c9` (blocked for the agent by the single-branch constraint); (3) resolve/waive R3 IS residue + R5 C-01; (4) second-company Shadow Run + C8/C9 packaging/SBOM/signing + **sign C10**. See ADR-037 + `docs/release/RELEASE_CHECKLIST_v1.0.0.md`. Verify the merged head live on GitHub. Do not tag.
