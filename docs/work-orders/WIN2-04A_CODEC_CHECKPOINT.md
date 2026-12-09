# WIN2-04A codec development checkpoint

Independent disjoint work during PH1-03b199 and sourceMIME200; not in either PR.
Prepared services/workspace_workbook.py and test_workspace_workbook.py:
39localPASS,46services mypyPASS, ruff/formatPASS. No DB writer, HTTP importer,
preview receipt or financial activation exposed. Pure wire codec is not atomic
import acceptance; later confirmation must reject every error before any write.

Six exact sheets Guide/Period/Ledger/Notes/Mappings/FormulaRows; text-only wire
values preserve9007199254740998/leading zeros/missing vs zero; explicit operations,
base revision/digest/source fingerprint/fileID/mode/number policy/export kind.
Strict header/version/row/column diagnostics in Persian, malformed XML/ZIP,
expansion budget and macro/external-workbook-link rejection. Deleted omissions
never become operations; server IDs/bindings are not trusted by this codec.

Current base2018b73e581aabc5138d84ced09f6b0daab0e0d78d2 verified. XML external
relationships/entities and forged dimensions covered; ledger full/general/
subsidiary identity fields clarified, blank/synthetic/current kind retained. Keep
operation semantic validation in upcoming server-side planner. Updated original
04A role labels to A1 analyst/B1 codec+DB/F1 UI/D1 security+delivery/T1 independent.
Allowed next codec-only PR paths: the2prepared files, original04Aworkorder,
this checkpoint, optional docs/contracts/workspace_excel_v1.json, status/log.
Actual atomic service/API/UI and bothDB races require later focused slices;
never wrap separately committed apply_change calls and call it atomic.

39development tests PASS/92%module coverage and46services mypyPASS. Machine wire
contract351lines validated against runtime headers/ops/limits. This checkpoint
is a candidate, NOT independent T1 approval or a transactional import claim.

PR202 review4859918743 found openpyxl silently truncates >32767character
strings during assignment. Three regression failures reproduced on f0b46f7;
validate exact string type/length BEFORE sheet.append, reject rather than lose
source metadata. Persian32767character boundary roundtrip also tested.
Updated43localPASS/91%modulecoverage/46servicesmypyPASS. Initial T1 stopped
before completion; cannot be used for acceptance. Restart fresh on revised head.
