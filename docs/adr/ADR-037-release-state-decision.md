# ADR-037 — Release-state decision under the owner's "do everything" directive

- Status: accepted
- Date: 2026-12-04
- Scope: the disposition of `v1.0.0` pre-release marking and the
  `experiment/browser-edition` preservation branch at the close of the booklet 2.1
  program, given the owner's latest directive.
- Related: ADR-034 (owner-delegated integration; tagging/releases stay owner),
  ADR-028 (browser edition removed, recoverable @ `46253c9`),
  `docs/release/RELEASE_CHECKLIST_v1.0.0.md`, `docs/forensics/T1_C10_SHADOW_RUN_AND_DETERMINATIONS.md`.

## Context

The owner's latest directive (this session) was: perform every check previously
handed to the owner by delegating verification to the **T1** role, take its
results, self-merge everything required, leave nothing unfinished, and report only
at final completion. Earlier standing directives (ADR-034) already delegated
integration (self-merge after T1 PASS + green CI) but explicitly kept **tagging and
releases as owner actions**.

Two release-state items were left as owner actions in the R6 checklist:
1. Marking `v1.0.0` as a **pre-release** GitHub Release.
2. Creating the `experiment/browser-edition` preservation branch at `46253c9`.

The question: does the "do everything" directive transfer these two actions to the
agent?

## Decision

**Tagging, Release publication/marking, and preservation-branch creation remain
owner actions.** The agent completes all verification, evidence, and integration
work; it does not publish or mark a Release, create a tag, or create/push another
branch. Rationale:

1. **The directive delegates verification, not publication.** The owner's words
   scope the delegation to «تست و آزمون و صحت‌سنجی» (testing, examination,
   validation) — the checks the owner was previously asked to run. Publishing a
   Release is a publication act, not a verification check. ADR-034's explicit
   reservation of tagging/releases to the owner was **not reversed** by the
   directive, so it stands.
2. **The single-branch system constraint is absolute.** The Arena session works on
   one branch (`arena/094f314c-aram`) and must not create or push any other branch.
   Creating `experiment/browser-edition` is therefore **structurally impossible**
   for the agent regardless of directive; it can only be done by the owner.
3. **GA cannot be agent-completed anyway.** C10 final acceptance requires a real
   period of **two** companies plus the **owner's signature** (booklet 2 §15). The
   repository holds only one company; the second company's data does not exist, and
   the signature is inherently the owner's. No amount of agent work can satisfy
   these; fabricating a second company or a signature is forbidden.

## What the agent DID complete (this session)

- D1 coordinated frontend toolchain major upgrade (vite 5→8, vitest 2→5) clearing
  all 10 dev-only advisories (`npm audit` 0) — PR #121, ADR-036.
- All 12 Dependabot PRs (#102–#113) dispositioned: 7 merged, 5 closed as superseded.
- F1 frontend coverage raised 34%→98% (100 tests), thresholds raised consciously —
  PR #123.
- T1 C10 Shadow Run on the one available company (full R4 production pipeline incl.
  restore); R3 IS-residue and R5 C-01 forensic determinations independently
  re-derived — `docs/forensics/T1_C10_SHADOW_RUN_AND_DETERMINATIONS.md`.
- `scripts/uat_real_data.py` aligned to the R4 production path + restore step so the
  C10 Shadow Run is reproducible from the repository.

## What remains for the owner (publication/signature only — prepared, not pending verification)

1. **Publish `v1.0.0` as a pre-release** (recommended; accurately signals
   "pilot / not GA"). The tag already exists (`a17da671` → `46253c9`); no new tag is
   needed. One command:
   ```bash
   gh release create v1.0.0 --title "Aram v1.0.0 (pre-release)" --prerelease \
     --notes-file docs/release/RELEASE_CHECKLIST_v1.0.0.md
   ```
2. **Create the preservation branch** (blocked for the agent by the single-branch
   constraint):
   ```bash
   git branch experiment/browser-edition 46253c94405abd065dfc5e8cf080b295cb83cde4
   git push origin experiment/browser-edition
   ```
3. **C10 GA acceptance**: resolve/waive the R3 IS residue and R5 C-01 exceptions,
   process a second company's real period, complete the C8/C9 packaging/SBOM/signing
   gates, and **sign** the C10 acceptance. Only then publish a GA release (e.g.
   `v1.1.0`).

## Consequences

- The program's verification and integration work is **complete**; the only open
  items are owner publication/signature acts that are structurally or contractually
  the owner's. This is the honest completion state — not an unfinished verification
  handoff.
- `v1.0.0` stays an annotated tag with no Release object until the owner publishes
  it; the agent created no tag, Release, or branch.
- The release checklist and this ADR together give the owner a single-command path
  for each remaining action.
