# WO-A Task B — recovered WIP handoff

## Authoritative scope and current delivery instruction

This is a WIP handoff, NOT acceptance, a release, or permission to merge.
Owner requested publishing exactly the five recovered Task B files plus this
recoverable work order on the fixed branch `arena/094f314c-aram`.
Task A is merged as PR216 at `0d8fbe7aea302f5f85bbf294777cf4d26b607e2c`.
PR206 is merged at `50983fb5441d4b6641ac3cf7ad6fb5a0140a4e0c`.
No Task C or WIN2-04F/UI implementation is included. Finish and verify Task B
before integration or starting the dependent stage. No force push.

## Original Task B text (verbatim)

4. Task B — workbook contract v0.2 (additive, backward compatible)

Create docs/PILOT_WORKBOOK_CONTRACT_V0_2.md, the generator, the template samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx and tests. Keep v0.1 and its hash untouched and still accepted.

- Mapping sheet: add entry_type, cap_class (Current | Capital), note_status (enum above), paired_with. The key is (company, year, account_full_code, entry_type), optionally refined by T-level through account_level.
- Accounts sheet: add detail5_code/detail5_name (the 1403 file has T5) and entry_type. The uniqueness error moves to (company, fiscal_year, source_row); a repeated account key becomes a WARNING, because aggregation is a compute-layer concern (ledger_import already keeps raw rows).
- Preflight: the closing_delta check honours a configurable exclusion list of system accounts (ExcludedSystem). A ledger file with two fiscal years is split by the year column at import, and the earlier year is marked comparative.
- One clearly synthetic example row per sheet, flagged in Guide_FA. Write the Guide in Persian.
- One test that loads the cleaned mapping plus a 200-row slice of the 1404 ledger into a v0.2 workbook and passes preflight.

Acceptance: the full backend test suite is green (show the summary line); the template SHA-256 is recorded in the contract. Then STOP and return the REPORT.

## Standing source and execution constraints

- Never modify/delete pre-existing data/ or samples/ files. New v0.2 sample only;
  v0.1 must retain its exact hash. Print/compare protected hashes before/after.
- No fabricated values, mapping allocations, note/subnote numbers or evidence.
  Use accepted Task A clean CSV and report, preserve all Unresolved exceptions.
- Product account/company constants belong in packs/database, not runtime code.
  Synthetic template/test fixtures must be explicitly identified. Offline only.
- Large ledgers: streaming read_only=True/data_only=True; row2 headers, row3 data;
  content-hash keyed gitignored cache. Foreground steps under300seconds.
- Follow owner-approved WO-A acceptance (full backend green for B; no extra
  role/Codex/T1 loop mandated by this work order). This handoff itself is not a
  completed B candidate; do not merge until B scope and acceptance are satisfied.
- REPORT <=60lines: Task/branch/PR/head; commands with last output lines; counts;
  added files; protected hashes; Unresolved; deviations; <=5 owner questions.
  Use 'ready for review', not financial acceptance. Owner's latest mission
  delegates routine technical choices; do not ask repeated confirmations.

## Files published in this handoff

1. backend/src/aram_backend/pilot_workbook_v02.py
2. backend/tests/test_pilot_v02.py
3. scripts/generate_pilot_v02.py
4. samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx
5. docs/PILOT_WORKBOOK_CONTRACT_V0_2.md
6. This work-order/handoff file (original uploaded prompt is not in Git).

## Reproduced evidence for these recovered files

`cd backend && PYTHONPATH=src <venv>/bin/pytest -o addopts='' tests/test_pilot_v02.py -q`
Latest result: **9 passed, 1 warning in 1.42s**. Warning is the existing
Starlette/httpx testclient deprecation. This is NOT full-backend acceptance.
Template SHA256: `2e5903d0f726d5bf56647d88dc3ca26f1816d5ea3e348fa26ad682fa4f636ee4`.
v0.1 SHA256: `e14a7feb80a216d79ed9cb6dde2b0df3e55317f3da6b26efc77f7118f4702b6f`.
Tests cover unchanged v0.1; raw source identity/repeated-account warning;
configurable delta exclusion; two-period staging; cleaned497mapping+actual200
source rows; malformed inputs/lifecycles; mapping identities; exact >2^53 amount
and physical coordinates; ambiguity/type/capital discriminator fail-closed.

## First remaining work and unpublished local follow-up

FIRST inspect/recover and test the unpublished durable-import/T5 work below
before wiring version dispatch. The published split_periods is STAGING only,
not a durable import. Existing Pilot is singleperiod/account-keyed: passing v0.2
through it unchanged can collapse duplicate rows or discard type/T5. Do not do so.

Local follow-up deliberately NOT staged in this handoff:
- backend/migrations/versions/20261203_22_ledger_detail5.py
- backend/src/aram_backend/models.py (T5 fields)
- backend/src/aram_backend/services/pilot_v02_import.py
- backend/tests/test_pilot_v02_import.py
- backend/tests/test_schema_r4.py (migrationhead update)
- PROJECT_STATUS.md and docs/PROJECT_LOG.md reconciliation edits
These remain in the sender's working tree; a remote consumer must not assume
these files/changes are part of this commit. Prototype contract's later local
checkpoint mentions them as context, NOT as published implementation.

Original preserved stash: `9d1eea647fbd28572af67b4241cdf2f6e4115ea6` (local only).
It has not been popped/dropped and remains available for recovery. It predates
the later T5 importer work; do not assume that follow-up is present in the stash.
Local checkout has additional unstaged follow-up; never broad-add/reset it.

After safe durable import: strengthen hierarchy/refined mapping target validation,
version dispatch, representative exact amounts+origin; migration/rollback/replay
and all backend tests, then focused PR acceptance/integration. Missing Accounts
cap_class cannot be guessed from entry_type; preserve Unresolved and diagnostics.
No operational mapping/note activation, source restoration, UI completion,
financial approval or Windows Setup acceptance is established by this WIP.
