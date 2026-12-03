# Aram — Latest Handoff Prompt

> Durable accepted-state record with persistent role assignments and recovery workflow.
> GitHub remote evidence remains authoritative. Always fetch the live branch head and open PRs before acting; recorded SHAs are verified events, not perpetual current-head claims.
> Handoff cadence: refreshed at the end of each B-category (B0…B12) and on governance change, not after every commit (booklet §0.5; ADR-026).

## Accepted repository state

- Repository: davoodmehraban89/Aram
- Canonical branch: `source-data-cleanup`
- **Live accepted head: `46253c94405abd065dfc5e8cf080b295cb83cde4`** — squash merge of [PR #96](https://github.com/davoodmehraban89/Aram/pull/96) at 2026-12-03T15:22:02Z (owner final acceptance).
- **Release tag `v1.0.0`** → `46253c94405abd065dfc5e8cf080b295cb83cde4` (owner-authorized, pre-mission). Author does not tag (§19).
- Post-merge CI on accepted head: [Backend #47137691800](https://github.com/davoodmehraban89/Aram/actions/runs/47137691800) ✅, [Frontend #47137691857](https://github.com/davoodmehraban89/Aram/actions/runs/47137691857) ✅.
- Booklet Phases 0–9 are **VERIFIED_AND_MERGED** at this head (319 backend tests; see `PROJECT_STATUS.md`).
- Earlier accepted control events: PR #1/#4/#6/#8/#10/#12/#13/#15/#18/#19/#20/#21. Closed-unmerged PR #7/#9/#16/#17 contribute no accepted code (reference only).
- Authoritative work order: «کتابچهٔ اجرایی تکمیل Aram» v1.0 at `docs/booklet/BOOKLET_v1.0.md` (SHA-256 anchor in `docs/booklet/MANIFEST.json`, ADR-025).

## Active mission — B0…B12 remediation

One focused PR per category, strictly sequential (next only after prior acceptance). Executor only; independent reviewer separate; no "done" without evidence (§19). Ambiguities closed via §17 (default + proof + ADR), never by querying the owner. `data/` + `samples/` read-only with before/after tree-hash evidence per PR. No merge, no tag, no binaries/secrets committed.

- **B0 (this PR, IN_PROGRESS):** booklet version-controlled + manifest (ADR-025); `PROJECT_STATUS.md` rewritten to GitHub reality; 14 root analytical docs → `docs/archive/`; AGENTS.md ↔ §0.5 conflict resolved, handoff cadence → per-category (ADR-026); `docs/discrepancies.json` skeleton.
- **B1…B12:** NOT_IMPLEMENTED; see the category table in `PROJECT_STATUS.md` for scope. B12 history rewrite BLOCKED absent explicit owner directive.

### B0 protected-data evidence

- `data/` tree `2ef8a512523f62f0cf84c5009f141be2f8a9cb5f`, `samples/` tree `00aba54b1dc30485ba9b164c8036a7b4bbe9020e` — unchanged before/after (B0 is docs/process only).
- Working branch `arena/094f314c-aram` aligned to accepted base `46253c9` via merge (no force-push).

## Durable role-based operating model

- Permanent source: `docs/handoff/MASTER_RECOVERY_PROMPT.md`
- Decision record: ADR-011 in `docs/DECISION_LOG.md`
- Introduced through: [PR #20](https://github.com/davoodmehraban89/Aram/pull/20)
- Davood is Project Owner and the accounting/product authority.
- ChatGPT chat is Operational Coordinator: recovery, task scoping, implementation prompts, first-pass review, and copy-ready handoffs.
- Implementation agent (Arena/Jules): exact-base focused implementation, tests, PR, and evidence; never merges its own PR.
- Independent reviewer / authorized maintainer: technical sequencing, remote evidence review, conflict resolution, acceptance decisions, and merges under owner delegation.
- GitHub is the evidence source of truth.
- Accounting ambiguity, material scope, protected-data changes, releases, destructive actions, credentials, and new external authority remain Davood escalation points.
- A repository mismatch pauses only the affected task without edits; it does not halt the project.

## Governance and release reality

- GitHub remote evidence outranks this record and every agent report.
- The accepted branch is currently unprotected; explicit review discipline is mandatory.
- Tag `v1.0.0` exists on `46253c9` (owner pre-mission authorization); no further tagging without owner directive.
- Canonical financial XLSX/PDF and source data remain protected.
- Green CI on an unmerged PR is not acceptance evidence.
- Windows EXE not built; clean-machine install log + §14 UAT signature pending (Phase 9 release checklist, owner).

## Single next action

Independent GitHub review of the B0 PR (booklet reference + lightweight-process reconciliation). After B0 acceptance, start B1 (security fail-closed) from the new accepted head. Do not merge or tag; do not begin B1 before B0 acceptance.
