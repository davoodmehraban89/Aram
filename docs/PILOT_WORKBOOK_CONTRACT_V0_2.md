# Pilot workbook v0.2 — work in progress, NOT ready for review

> Current publication scope: see [Task B handoff](work-orders/WO_A_TASK_B_HANDOFF.md).
> Later import/T5 implementation described in historical checkpoints below is
> local follow-up, NOT included in the recovered-five-file WIP commit.
> Latest published-file focused run: 9 passed, 1 warning in 1.42s.

Additive prototype only. v0.1 remains unchanged, including its existing validator.
Do not use this prototype as a financial approval or a durable import endpoint.

## Headers
All v0.1 sheet headers retained in order, with these appended columns:
- Accounts: detail5_code, detail5_name, entry_type.
- Mapping: entry_type, cap_class, note_status, paired_with.
- cap_class: Current | Capital (blank only where classification is unknown).
- note_status: Mapped | NoNote_PairedZeroNet | EquityOnly | ExcludedSystem | Unresolved.
- Codes are text; entry_type uppercase. No sign/type conversion inferred.
- Raw row identity is company_code/fiscal_year/source_row; repeated account/type
  is a warning, not a raw-row uniqueness constraint.
- Nonzero closing_delta remains an error unless explicitly excluded through
  trusted excluded_system_accounts configuration. Exclusion is a warning, not
  permission to change or conceal source balances. Declared delta must be exact.
- split_periods produces company/year import STAGING and marks earlier declared
  year comparative. No durable database import integration is implemented yet.

## Synthetic template
Generator: scripts/generate_pilot_v02.py (offline, fixed ZIP/core timestamps).
Template: samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx.
SHA-256: 2e5903d0f726d5bf56647d88dc3ca26f1816d5ea3e348fa26ad682fa4f636ee4.
One synthetic example per sheet, Persian Guide_FA and explicit synthetic labels.
v0.1 SHA-256 remains e14a7feb80a216d79ed9cb6dde2b0df3e55317f3da6b26efc77f7118f4702b6f.

## Executed evidence and outstanding gates
- Four focused tests PASS0.60s, including unchanged v0.1 preflight, v0.2 sample,
  repeated account warning/source-row rejection, configurable system delta,
  two-year staging/comparative flag and cleaned497mapping + actual200ledger rows.
- The source-slice test stages subsidiary code as account_full_code only for
  validator checks; it does NOT prove canonical hierarchy or durable import.
- Relevant new files ruffPASS. Generator rerun twice identical SHA above.
- Existing12 data/samples file hashes before/after identical (Task A output now
  also protected). Scratch is .cache/, locally git-ignored, no source edits.
- TODO: strengthen v0.2 lifecycle/hierarchy/mapping key/discriminator/target
  validation; wire version dispatch and actual durable import preserving both
  years/source lineage; test invalid/ambiguous mapping cases; real full backend
  suite in foreground batches below300seconds; focused PR publication.
- No full backend suite PASS claimed. Task B NOT complete; Task C NOT started.

## Continuation
Owner approved Task A and starting B. Fixed branch arena/094f314c-aram at
7dc864fd032f0c4ae4d650d89304a01286a6d914 with owner-approved pre-existing broad
working-tree changes; avoid broad git add/reset or force-push. ExistingPR206 is
not TaskA/B. Only added files for these tasks so far; no commit/push/merge.
Use .cache/wo-a-venv/bin/python, environment has backend[test,ci] installed.
First next action: validate current source hierarchy/import path with grep,
then strengthen/wire v0.2; do not count permissive standalone preflight as
end-to-end import acceptance. Full source hash manifest .cache/wo-b-before.json.
No T1/Codex roles for this order; no edits to old data/samples; stop after B
REPORT and require approved before C.

## Latest Task B checkpoint
Owner requested continuation (not approval of Task C). Safety baseline3FAIL:
invalid ZIP, whitespace type/lifecycle, duplicate mapping identity/invalid level;
fixed7v02PASS0.89s. Pilot/hierarchy/parser/ingestion regression92PASS15.22s.
Template and v0.1 protected hashes unchanged; no persistent import activated.
Full-suite foreground bounded steps:96test files collected to
.cache/wo-b-test-files.json. Batch1 files[0:24]313PASS7skip70.85s;
batch2 files[24:48] stopped at260seconds (exit124), NOTPASS. Narrow this batch
rather than rerunning unchanged. Logs .cache/wo-b-suite-{1,2}.log. Initial batch
launcher resolved venvpython symlink to system interpreter and failed missing
pytest; corrected launcher preserves venv executable path. No false fullsuite
summary. No T1/Codex loop, no PR/commit/push yet, no modifications to canonical
files or v0.1 implementation. Remaining integration is substantive: oldPilot
parse_pilot_model deliberately requires singlecompany and builds account-keyed
model; accepting v0.2 bytes there without typed/rawrow persistence would lose
entrytype/duplicates. Keep prototype isolated until multi-year safe import exists.
Firstnextcommand inspect test-files[24:48], split into smaller foreground steps;
then implement durable additive importer with exact raw identities/type/T5 and
atomic bothyear/source metadata tests. TaskC blocked pendingB REPORT+approved.

## Current recovery on accepted Task A base
Live verifiedbase0d8fbe7aea302f5f85bbf294777cf4d26b607e2c; #206 and #216
merged (status/log sync prepared with their GitHub verdict links). Five TaskB
prototypefiles recovered ONLY from stash9d1eea6; UI and all other stashfiles
still frozen. Readonly mapping_effects emits physical workbook/source row,
exactDecimalclosing, candidateID/row and reason. Multiplematches and missing
cap_class discriminator failclosed; account entry_type is never rewritten.
NinefocusedPASS13.49s after setting PYTHONPATH=src to avoid stale editable/tmp
provenance. No importer/dispatch/fullsuite/PR acceptance claimed. Contract
problem: Mapping has cap_class but Accounts lacks it; do NOT assume Current
or Capital from type. Need explicit evidence/field before operationalattribution.
Next FIRST implement/test safe rawrow/type/T5 multiyear durable import boundary
and strengthen key/hierarchy validation; fullsuite in boundedforeground batches.
No owner routine confirmations needed; TaskC only AFTERTaskBverified+merged.

## Atomic raw import implementation checkpoint (uncommitted)
New services/pilot_v02_import.py opt-in service now splits all declared company
periods in one locked transaction, verifies selected DBcompanycode/canonical
kol+subsidiary identity, persists distinct rawLedgerBalance rows/types, registers
identical immutable source workbook peryear and appends hash-chained retained
audit manifest with comparative flags, physicalAccounts+originalsource rows,
version and all mappingeffects. Identicalfile/year replay returns oldmanifest;
no automatic NoteDefinition/MappingRule activation/inferred allocations.
New migration22 adds LedgerBalance detail5_code/name with empty defaults; old
amounts unchanged, downgrade refuses populatedT5. Freshinitialmigration uses
currentmetadata, so upgrade checks existingcolumns to avoid duplicate additions.
SQLite/PostgreSQL actualimport tests preserveT5/type/sourcebytehash/replay and
prove late secondperiod auditfailure rollsback BOTHyears+ledgers+sources.
13v02+dualDBtestsPASS5.17s;18withledgerregressionPASS12.07s. Broader115regression
PASS2skip37.32s after9expected-schema-head failures corrected21→22 in schema
roundtriptests. Initial migration duplicatecolumn defect fixed before these
passes, not concealed. No fullbackendPASS/CI/PR/acceptance yet.
Representative200sourceaccounts now read realkol with read_only/data_only;
canonical account=sourcekol+حساب, not subsidiary masquerading asfullcode.
Cleanmapping rawaccountcodes still not assigned inferredgeneral/note/subnote.
Mypy services now3errors innote_engine identity narrowing only; newservice
missingannotation fixed. MUST compare sameenvironment base/candidate before
calling this pre-existing; do not suppress/edit unrelatednoteengine here.
Remaining: route/versiondispatch (oldsingleperiodPilot cannot swallowrawrows),
T5migrationdata-preservation/downgrade test, stricterhierarchy/mappingtargets,
representative import exactamount+origin evidence and fullbackendsuite bounded
foregroundsteps. No stageC/UI work. Sourcehashbaseline .cache/wo-b/protected-before.json.
Next firstcommand freshfetch+basecheck then targetedmigration/import regressions;
base0d8fbe7, allchangesuncommitted, noPR. Keep scope<=1500productionlines; if
exceeded split only independent prerequisites, never claimTaskBcompleteearly.
