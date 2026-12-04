# ADR-031 — R2: the full C-01..C-15 control set and what "cannot run" means

- Status: accepted
- Date: 2026-12-04
- Scope: booklet 2.1 task R2 (booklet 1 §7 controls C-05…C-15)
- Supersedes: nothing. Extends ADR-013 (debit-positive rial), ADR-014 (code identity).

## Context

Before R2 only C-01…C-04 existed. A year could be approved while eleven controls
had never been evaluated, and the preflight endpoint reported four controls as if
that were the whole set. Booklet 2.1 R2 requires all fifteen, and requires that a
control which cannot run says so and blocks approval.

## Decision 1 — an unrun control is never a pass

`ControlResult` gains `ran: bool`. A control whose inputs are unavailable returns
`passed=False, ran=False` with the message `اجرا نشد: <دلیل>`. Approval blocks on
any ERROR control that is not `passed`, so an unrun ERROR blocks exactly like a
failed one. `run_controls` always returns fifteen results in stable order, with or
without a context — the set can never silently shrink.

The UI shows «اجرا نشد» separately from «رد» so the operator sees the missing input
rather than a phantom accounting error.

## Decision 2 — severities follow booklet 1 §7, not convenience

C-05…C-12 are ERROR. C-13 is ERROR in CI and INFO in the UI (`ControlContext.mode`).
C-14 and C-15 are WARN and never block. No severity was softened to make a year
approvable.

## Decision 3 — role designations are explicit data, never inferred

C-08 needs a retained-earnings figure and C-10 needs cash. Guessing them from a
note title or number would fabricate accounting meaning, so they are read from
`NoteDefinition.configuration_json.role`, an explicit enum (`retained_earnings`,
`cash`) exposed on note create/update and selectable in the notes manager. No
role set ⇒ the control reports «اجرا نشد» and blocks.

C-09 likewise uses only notes explicitly sectioned `Equity`; C-11 treats a parent
as existing when the year declares it (account versions, ledger account codes, or
the `kol` general code the ledger row carries) and checks the child sum only when
the ledger also posts the parent itself, per booklet 1 §7.

## Decision 4 — a refused approval is audited

Previously a blocked approval wrote nothing. That hid who attempted approval and
which controls stopped them. R2 appends an `approve` entry with
`approved: false`, the blocking codes and the unrun codes, and commits it. The
year stays Draft. The log stores only a hash, so the test recomputes the payload
hash to prove what was committed to. This reverses the earlier
"blocked approval writes no audit" expectation; the old test was updated, not
deleted.

## Decision 5 — controls and the engine must read the same figure

`build_statements` treats a reclassified row's `statement_balance` as authoritative
and already presentation-signed, falling back to `sign × closing` otherwise
(ADR-013/018). The first R2 context builder used raw `closing`, which would have
made C-06/C-07 compare two different rules and invent differences on exactly those
rows. `BalanceRow` now carries `statement_balance` and a single `display(sign)`
method implementing that rule, and the context uses it. C-01/C-02 still audit the
raw debit/credit columns, because that is what they are for.

Witness: `TestReclassifiedRowsAgreeWithTheEngine` — the engine's line total, the
context's note total and its line total are all 777 on a row whose CLOSING is 0.

## Decision 6 — the API must be able to reach an approvable year

Requiring C-05 without a way to load a prior year would make approval impossible
forever. `POST /companies/{company_id}/years` adds a fiscal year to an existing
company (duplicate year ⇒ 422). `tests/helpers_complete_year.py` builds a complete
approvable year **through the public API only**, which doubles as proof that the
surface is sufficient.

## Consequences

- Real 1404 data cannot be approved yet: it has no prior year loaded and no
  designated notes. That is the correct, conservative outcome, not a regression.
- The ingestion preflight (`services/preflight.py`) now also returns fifteen
  results; without stored context it can never claim a year is approvable.
- Legacy tests that asserted a four-control set or approval after mapping alone
  were updated to the new contract. No test was removed to make the suite pass.
