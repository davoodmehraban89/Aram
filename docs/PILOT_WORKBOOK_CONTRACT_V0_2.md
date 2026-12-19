# Pilot workbook v0.2

An additive workbook contract for importing exact raw ledger data by fiscal
year. The v0.1 workbook and validator continue to support the original format.
See the [original Task B and recovery record](work-orders/WO_A_TASK_B_HANDOFF.md).

## Workbook format

All v0.1 headers are retained in order. The v0.2 columns are appended:

- Accounts: `detail5_code`, `detail5_name`, `entry_type`.
- Mapping: `entry_type`, `cap_class`, `note_status`, `paired_with`.
- `cap_class`: Current, Capital, or blank.
- `note_status`: Mapped, NoNote_PairedZeroNet, EquityOnly, ExcludedSystem, or Unresolved.

Codes are text, including leading zeros. Entry type is uppercase and stays as
supplied. An Accounts row is identified by company, fiscal year and original
source row. Repeated account/type keys generate a warning and remain separate.
For import, full account code is the canonical general plus subsidiary code.
Raw amounts use the existing signed 64-bit integer rial storage. Supply amounts
outside the exact spreadsheet integer range as text.

Preflight compares the declared closing delta with opening plus debit minus
credit minus closing. A nonzero delta is an error unless the server has
explicitly configured that account as a system exclusion. A correctly declared
excluded delta produces a warning. `ARAM_PILOT_EXCLUDED_SYSTEM_ACCOUNTS`
accepts a JSON array of account codes and defaults to empty.

## Durable import

`POST /api/v1/companies/{company_id}/pilot-workbook-v02/import` accepts a
multipart `file` for an authenticated preparer or admin. A workbook covers one
selected company. All declared years need to exist in Draft with at least one
source row each. Earlier declared years are recorded as comparative in the
receipt. The file's lifecycle labels do not change the stored period status.

Each year gets its own raw ledger version and source document. The references
share the original stored XLSX bytes. Drill-down uses the physical Accounts row
in that file. The immutable audit receipt includes the original source row,
mapping candidates, reason, exact closing value and period metadata. The
Accounts sheet has no cap_class. Cases that depend on it, have overlapping
matches, or lack a compatible note target remain Unresolved. This import writes
raw balances and audit evidence; mapping and note configuration still follow
their own workflow.

All periods commit as one transaction. Repeating the same bytes for the same
company returns the retained receipt. A rolled-back transaction may leave an
unreferenced content-addressed file; committed source registrations are the
authoritative provenance. Migration `20261203_22` adds T5 to raw rows. Its
downgrade refuses to discard populated T5 data.

## Templates and evidence

- Generator: `scripts/generate_pilot_v02.py`.
- v0.2: `samples/Aram_Pilot_Input_and_Mapping_Template_v0.2.xlsx`.
- v0.2 SHA-256: `2e5903d0f726d5bf56647d88dc3ca26f1816d5ea3e348fa26ad682fa4f636ee4`.
- v0.1 SHA-256: `e14a7feb80a216d79ed9cb6dde2b0df3e55317f3da6b26efc77f7118f4702b6f`.
- Each sheet contains a synthetic example and the Persian Guide_FA identifies it.
- `test_pilot_v02.py` checks the cleaned mapping and a 200-row slice of the 1404
  source. `test_pilot_v02_import.py` exercises authentication, migration, correct
  scope, exact amounts and provenance, replay and late transaction rollback.
