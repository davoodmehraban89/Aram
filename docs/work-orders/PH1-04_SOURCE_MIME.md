# PH1-04 — Preserve full XLSX source MIME on PostgreSQL

ACTIVE after PH1-03b #199 accepted (T1 verdict7557195995), squash5b31df898645c3189164eaa0c3c0a6787935a2a1; shared writers serialized.
Detected against0a8b2a5+race candidatebc13676; exact merged base reverify before edit.

A1 reproduction: test_source_mime.py downloads synthetic XLSX from actual app
then strict uploads on both engines and rereads committed source/bytes/rows.
SQLite PASS, PostgreSQL FAIL StringDataRightTruncation: actual XLSX MIME is65
characters, SourceFile.content_type is varchar64. No fixture or golden value fix.

B1 allowed: models.py content_type width only; new migration21; test_source_mime.py;
test_schema_r4.py head constant; backend-ci actualPG focused command; status/log/order.
Widen safely to128 on PostgreSQL, preserve every existing metadata/source value.
SQLite varchar length is unenforced: no table-copy/source-FK destruction required.
No input values or source bytes rewritten. Narrowing downgrade must fail if
long metadata exists, without truncating it. Empty upgrade/downgrade/reupgrade
and populated upgrade/preservation tested on actual engines.

D1/T1: fresh exacthead checkout/venv full backend80/domain90, actual SQLite/PG
HTTP download/upload/fresh reread and migration evidence, sameSHA greenCI,
independent review and ADR034 squash. No workbook importer or phase acceptance.
No financial activation, no artifacts/releases, protected sources unchanged.
Next: after199 accepted, change only width/migration/regression scope; independent
WIN2-04A codec and PH3 UI tests remain separate candidates.

Local implementation:4PASS5.63s actualSQLite/PostgreSQL app-download/upload,
full MIME and exact committed source bytes/ledger rows; populated20→21 upgrade
repeated without duplicate/change; narrowing long metadata refuses without loss.
Candidate awaits fresh exacthead T1/CI/review. No inherited199 acceptance.
