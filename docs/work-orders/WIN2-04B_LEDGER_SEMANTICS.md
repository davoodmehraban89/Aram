# WIN2-04B — exact workbook ledger semantic adapter

Base: accepted202 f47aabacbb59fb6bd236338d9bba2bdb43eaae10; fixed session branch.
M0/A1: codec acceptance does not authorize applying a workbook. Read-only
inspection found LedgerRecord.account_code is subsidiary whereas workbook
Ledger.account_code is the full canonical mapping key. Reusing the wire field
as LedgerRecord.account_code would corrupt identity on persistence.

Allowed paths: backend/src/aram_backend/services/workspace_ledger.py;
backend/tests/test_workspace_ledger.py; this order; PROJECT_STATUS.md;
docs/PROJECT_LOG.md. No other production paths or protected source changes.

B1: pure adapter of successful WorkbookData to immutable LedgerRecord tuple.
Use existing canonical hierarchy and normalization, preserve physical row numbers,
all detail dimensions, source note/detail note, exact rial Decimals; blank optional
statement_balance remains None. Required opening/debit/credit/closing cannot be
inferred as zero. Full key must reconcile with explicit general/subsidiary.
All-or-nothing result: any codec/semantic diagnostic yields no applicable records.
Keep mode returns no replacement, never touches retained balances. Reject malformed
or forged data objects rather than relying on assertions/client-provided scope.
Selected company/year/year_id are supplied by trusted caller and must match Period.
No database/API writer, financial rule or amount arithmetic. Whole-workbook graph
validation, fresh source/head/replay transaction and source-store handling remain
separate mandatory slices.

T1: independent exact-head ownclone/venv, focused adapter tests plus full backend,
actual required CI/review. Synthetic ledger only; test physical coordinates,
wrong company/year, >2^53, all dimensions, canonical key mismatch, blank vs zero,
malformed last row after valid rows leaves NO records. No claim of importer or
actualDB atomic confirmation acceptance from a pure adapter.
