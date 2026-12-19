# WO-A Task C — recovered original order

Base: `6bad2e5f29717403c4e956b597f28b89e11eb27b` (Task B #217 merged).

## Original section 5 (verbatim)

Using the existing import, aggregate, statement_build and statement_compare services, build the candidate Income Statement and Balance Sheet for 1404 (comparative 1403) from the two ledgers and the cleaned mapping, and compare line by line with data/official_statements/financial_1404.xlsx (values only).

- Output docs/reconciliation_1404.md: per line the built value, official value, difference and a probable cause class (missing mapping, Unresolved account, sign convention, equity-only account, unit or rounding, engine gap).
- Do not tune mappings to force a match, do not edit official data, do not hide a difference. If the engine lacks a capability, list it with the smallest proposed change; do not build large features in this task.
- Report the total unexplained difference per statement. Then STOP and return the REPORT.

## Standing constraints

One branch/PR; existing data/ and samples/ files immutable, print SHA256 before and after; stream XLSX read_only/data_only, cache in ignored scratch, foreground steps under 300s. No invented values, mappings or results. Status/log updates at most 10 lines each. Golden matrix is baseline only, not real-path acceptance. Owner latest instruction permits technical integration after same-SHA checks and ADR-034. Report calculated, official and unresolved separately.

## Checkpoint

Original uploaded TXT recovered and read in full. Live base confirmed. Local git ls-remote failed: Could not resolve host: github.com. No financial calculation, test or hash verification performed. Next in authenticated cloud checkout: `git fetch origin source-data-cleanup && git switch codex/wo-a-task-c` (or track origin branch); verify base, hash protected files, inspect existing services and execute actual dry run. This handoff is not reconciliation output or acceptance.
