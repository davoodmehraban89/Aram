# ADR-047 — Five-phase autonomous completion and resumable delivery

**Status:** adopted for the five-phase completion program upon integration of this decision
**Basis:** the project owner's 2026-12-07 direction to review, finish the product in five stages through the existing five-role model, carry on without routine owner confirmations, resume after infrastructure interruptions, and integrate the verified work into the default branch.

## Decision

- [The five-phase booklet](../booklet/ARAM_COMPLETION_FIVE_PHASES.fa.md) is the active execution order. Earlier booklets, accounting rules, ADRs and technical gates govern their respective requirements. Historical queues are evidence and input, with remaining work assigned to the five phases.
- M0 owns sequencing, ordinary in-scope technical decisions, recovery, technical acceptance and integration under ADR-034. A1/B1/F1/D1 implement assigned scopes. T1 independently reproduces evidence for every integration. No separate owner review is required for those actions. Scope each task to a verified remote base, bounded paths and a focused PR. At most one active writer per overlapping file area. Independent work may progress across phases before an earlier dependent gate closes.
- A stop condition in the acceptance policy applies to the affected candidate and its dependent work. On drift, preserve uncommitted changes, re-fetch and reconcile remote candidates, reissue a verified work order if permitted, and rerun the affected checks. On unavailable evidence, permission or infrastructure, record the exact blocker and advance independent work. Accept and merge only with each applicable gate met. Data-dependent accounting decisions stay unresolved until authorised evidence exists, with controls enforced and no repeated request for routine confirmations.
- No project-wide runtime deadline or stop-after-PR rule. On infrastructure interruption, keep a durable work checkpoint in the existing status/log and active PR. A continuation command resumes from verified remote state. A PR comment or local recovery reference is sufficient interim state when updates to the accepted branch have not yet passed review. No scheduling service is assumed.
- Distinguish technical integration and reproducible candidate artifact from official financial approval and GitHub release. Artifact, release and data rules in the acceptance policy and ADR-034 still apply. The program can integrate verified code and package workflows even when external evidence leaves a specific period or publication blocked.

## Consequences

The default branch remains reviewable throughout the program. The five phase gates require new evidence as applicable. The status log identifies the first executable work and any prerequisite external evidence, allowing a successor session to resume without past conversation.
