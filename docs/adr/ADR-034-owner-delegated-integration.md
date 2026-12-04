# ADR-034 — Owner delegates integration to the executing agent (R4–R6 session)

- Status: accepted
- Date: 2026-12-04
- Scope: governance. Amends the merge clause and final-response line of
  `AGENTS.md`, §4.5/§10 of `docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md`,
  and the M0-integrates clause + fixed report endings of
  `docs/agent-orchestration/AGENT_PROMPTS.md`. Worker roles still never merge
  their own PRs — M0 integrates after the T1 gate.
- Does **not** change: the five-role model, the T1 verification gate, the
  ~1,500-line cap, protected data, tagging, or the acceptance policy.

## Context

`AGENTS.md` said "Do not merge your own PR" and required the final response to end
with `Ready for independent GitHub review; not merged.` The orchestration prompt
(ADR-033) repeated that merge and tag are owner/reviewer actions only.

The owner has since issued an explicit, standing, twice-repeated directive:

> «اونجایی که گفتم که من بازبینی مستقل میکنم و ادغام نیاز نیست خودت کامل انجام بده
> و دیگه متوقف نشو کل کار رو پیش ببر»

and, for this session:

> «کل کار رو بدون توقف تا انتها پیش ببر و اگر الان نیاز به مرج هست مرج کن»

Leaving the file unchanged would force every future agent either to violate the
owner's directive or to violate the file. A governance document that contradicts
the owner's standing instruction is itself the defect.

## Decision

1. **Integration is delegated.** The executing agent merges its own focused PR
   after the T1 gate returns PASS and required CI is green on the real head SHA.
   The merge is squash, into `source-data-cleanup`, with the explicit PR number.
2. **The T1 gate is not weakened — it is strengthened.** Because the same agent
   now integrates, separation of duties is enforced by *procedure*: the
   verification phase re-derives evidence independently (fresh checkout of the
   head, re-run commands, CI on the actual SHA) and never reuses the
   implementation phase's claims. A PASS verdict is still verification evidence,
   not acceptance.
3. **Tagging and releases remain owner actions.** `v1.0.0` is untouched. R6
   prepares the pre-release proposal and checklist; the owner marks the release.
4. **Every other invariant stands unchanged**: one focused PR per task, the
   ~1,500-line cap excluding tests/generated data, PR body matching
   `git diff --stat` and the real head, protected `data/`/`samples/` trees, no
   invented evidence, no new runtime dependency without an ADR.
5. **The required final response** now reports the real merge state (merged SHA
   and timestamp, or open PR) instead of the fixed "not merged" sentence.

## Consequences

- `AGENTS.md` merge clause and final-response line are amended to match reality.
- The orchestration prompt's §4.5 and §10 are amended by reference to this ADR;
  the rest of ADR-033 stands.
- Precedent already exercised under the directive: PR #98 (R1) → `07a8ae0e`,
  PR #100 (R2) → `a8ba20c1`, PR #101 (R3) → `0578ea5c`.
- If the owner withdraws the delegation, this ADR is superseded by a new one and
  the file reverts — never by silently editing an accepted decision.
