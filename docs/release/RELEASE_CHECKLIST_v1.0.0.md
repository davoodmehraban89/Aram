# Aram v1.0.0 — Pre-release proposal & release checklist (R6)

> **Status: proposal + checklist only.** Marking the release, tagging, publishing
> artifacts, and creating the `experiment/browser-edition` branch are **owner
> actions** (booklet 2 §16 / §19; ADR-034 keeps tagging/releases with the owner).
> The agent prepares evidence and the checklist; it does **not** tag, create a
> Release, or mark anything. GitHub remote state is authoritative — every fact
> below was verified live via `gh api` / `git` on 2026-12-04.

## 1. Verified current state (evidence, not claims)

| Item | Verified value | How verified |
| --- | --- | --- |
| Tag `v1.0.0` | annotated tag object `a17da671ce1fef2415ce56ebec87b69da6ebb603` → commit **`46253c94405abd065dfc5e8cf080b295cb83cde4`** | `gh api repos/davoodmehraban89/Aram/git/ref/tags/v1.0.0`; `git rev-parse v1.0.0^{commit}` |
| Tag message | «Aram v1.0.0 — Booklet v1.0 Phases 0-9 (owner-accepted) … 319 backend tests green … Windows package built from packaging/build_desktop.py on a clean Windows host» | `gh api …/git/tags/a17da671…` |
| GitHub **Release** object for `v1.0.0` | **NONE** — the releases list is empty; `v1.0.0` is a tag only, not a published Release | `gh api repos/davoodmehraban89/Aram/releases` → `[]` |
| `experiment/browser-edition` branch | **absent** on the remote | `git ls-remote --heads origin experiment/browser-edition` → empty |
| Accepted branch head at R6 authoring | `source-data-cleanup` (R1–R5 merged: #98 `07a8ae0`, #100 `a8ba20c`, #101 `0578ea5`, #99 `70a0110`, #114 `3c7638d`, #115 `07e879b`, #116 `4dd29cd`, #117 `bf25724`, R5 #118 pending) | `git fetch`; `gh pr view` |
| Protected data | `data/` tree `2ef8a512523f62f0cf84c5009f141be2f8a9cb5f`, `samples/` tree `00aba54b1dc30485ba9b164c8036a7b4bbe9020e` — unchanged across R1–R5 | `git rev-parse HEAD:data HEAD:samples` |

## 2. Proposal: mark `v1.0.0` as **pre-release** (owner action)

**Recommendation.** When the owner publishes a GitHub Release for `v1.0.0`, set
**`prerelease = true`** (and do not mark it "latest"). Rationale — `v1.0.0` tags
the booklet-1 Phases 0–9 pilot, but the product is **not** at general-availability
acceptance:

- The governing roadmap is now **booklet 2.1 R1…R6 + booklet 2 C0…C10**. Final
  acceptance is **C10** (Shadow Run on a real period of **two** companies + owner
  signature), which is **not done**.
- **R3 PARTIAL**: BS 16/16 matched, but IS 6/6 is **source-data-blocked** (notes
  6/7/8/9/20-3; `docs/discrepancies.json` v2). Not a code defect — an owner/data
  escalation.
- **R5**: six C-01 source rows make fiscal 1404 **UNAPPROVABLE** until the owner
  resolves them (`docs/c01_exceptions.json`).
- **C8/C9 gaps**: Windows EXE not built on a clean machine; no DPAPI vault /
  encrypted backup / plugin allowlist / SBOM / signed updates yet; clean-machine
  offline install log pending.
- Frontend coverage is at the initial gate (30/70/40), not the 80/90 target;
  services-mypy is non-strict; six dev-only npm advisories await the vitest/vite
  major upgrade (prod audit clean).

A pre-release flag accurately signals "pilot / not GA" without rewriting history
or moving the tag. **The agent does not perform this action.**

### Owner commands (for the owner to run — not executed by the agent)

```bash
# Create the Release from the existing tag, marked pre-release (no new tag):
gh release create v1.0.0 --title "Aram v1.0.0 (pre-release)" --prerelease \
  --notes-file docs/release/RELEASE_CHECKLIST_v1.0.0.md
# …or, if a Release already exists, flip the flag:
gh release edit v1.0.0 --prerelease
```

## 3. `experiment/browser-edition` branch (owner action)

The browser edition was removed in **C0 / ADR-028**; it remains recoverable from
history at `46253c9` (the `v1.0.0` commit). Creating the preservation branch is an
**owner action** (the Arena session is single-branch and must not create/push
other branches). Suggested owner command:

```bash
git branch experiment/browser-edition 46253c94405abd065dfc5e8cf080b295cb83cde4
git push origin experiment/browser-edition
```

The agent neither creates nor pushes this branch.

## 4. Release checklist — C10 general-availability acceptance (owner)

Every box is an **owner** gate; the agent supplies evidence only. Do not mark GA
until all are satisfied.

- [ ] **R1–R6 accepted** on `source-data-cleanup` (R1 #98, R2 #100, R3 #101
      PARTIAL, R4 #117, R5 #118, R6 this PR). R3 IS residue resolved or formally
      waived by the owner; R5 C-01 exceptions resolved or formally waived.
- [ ] **C0…C9 accepted** per `PROJECT_STATUS.md` (persistent core, connectors /
      Source Adapter, packs, generality grep test, exact-rial UI, security vault /
      encrypted backup / plugin allowlist, offline Windows packaging).
- [ ] **Clean-machine offline install log**: build the Windows EXE from
      `packaging/build_desktop.py` on a clean Windows host; install with **no
      network**; capture the install + first-launch log (loopback only, launch
      token, `alembic upgrade head` + trigger check on first run — R4/ADR-035).
- [ ] **Retained artifact + checksums**: the signed installer/build retained with
      SHA-256 recorded; recovery steps documented (approved artifact task).
- [ ] **SBOM** generated for the shipped runtime dependencies.
- [ ] **Signing**: code-signing certificate applied; signed-update channel with
      auto-rollback designed (C9).
- [ ] **Shadow Run (C10)**: a real period of **two** companies processed end to
      end (import → map → build → controls → approval → export → backup/restore),
      results reconciled, discrepancies recorded one-by-one.
- [ ] **Owner signature**: Davood signs the C10 acceptance (booklet 2 §15).
- [ ] **Release decision**: owner publishes the `v1.0.0` Release as **pre-release**
      now; a later GA release (e.g. `v1.1.0`) only after C10 signature. **No agent
      tagging.**

## 5. What the agent did / did not do (R6)

- **Did**: verified the live tag/Release/branch state; authored this proposal +
  checklist; updated `PROJECT_STATUS.md` (R6 row + release-procedure pointer) and
  `docs/PROJECT_LOG.md`.
- **Did not**: tag, create/edit/publish any Release, mark pre-release, create or
  push `experiment/browser-edition`, build/sign an artifact, or change protected
  data. All of those remain owner actions.

## 6. References

- `PROJECT_STATUS.md` — «Release procedure (owner)», R-task table, C0…C10 roadmap.
- `docs/adr/ADR-028-remove-browser-edition.md` (browser edition recoverable @ `46253c9`).
- `docs/adr/ADR-034-owner-delegated-integration.md` (integration delegated; **tagging/releases stay owner**).
- `docs/adr/ADR-035-alembic-only-production-schema.md` (first-run migrate + trigger check).
- `docs/discrepancies.json` (R3 IS residue), `docs/c01_exceptions.json` (R5).
- `packaging/build_desktop.py`, `packaging/aram.spec` (offline Windows build recipe).
