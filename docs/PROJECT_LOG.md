# Project log

Prior append-only history (300 lines) is preserved byte-for-byte in [PROJECT_LOG_through_A03_stage0.md](archive/PROJECT_LOG_through_A03_stage0.md). Archived when starting A03a to respect the active-log 300-line cap; earlier archive links in that snapshot are historical root-relative references.

## 2026-12-03 — A03a: shared persisted-period contract

- Base `b90207f3882ffe2bf8bd0ab3751b4290734f0e21` (#171 MERGED), fixed branch `arena/094f314c-aram`. Work order `docs/work-orders/A03A_PERSISTED_PERIODS.md`.
- B1 adds read-only latest-version current/prior presentation shared by list API and export collector/JSON. Same-company previous fiscal year only; note-number+section identity; ambiguous/missing source stays explicit; unmatched comparative lines exposed separately. Exact rial strings and MR display; per-period statement/version/line provenance. Basis is persisted_statement, never falsely labelled restated/as-reported. No GET builds or implicit fixtures.
- Nine new contract cases plus regressions: full backend 869 passed/1 skipped, coverage 91.99%, domain98%. Ruff, format and mypy domain/services PASS from backend CI cwd/config. A transient local types-openpyxl install exposed unrelated stub warnings; removed to match unchanged CI environment, no dependency file modified.
- UI and print/Excel comparative consumers remain subsequent scopes: A03 is PARTIAL, no opening/restatement input persistence or official comparative parity claimed. Current renderer values unchanged, no matrix gain/source/schema/dependency/tag changes. Fresh-checkout T1 and actual-head CI required before integration.

## 2026-12-03 — A03b: web consumes persisted comparative periods

- Base `e268057c20e69500a78d1a999e4c86a18104cf57` (#172 MERGED). A03a fresh-checkout full suite 869 PASS/1 skipped, final coverage91.97%, domain98%; actual-head Backend/Hygiene CI PASS. Archived old log remains verbatim.
- F1 uses API period years/exact-rial values/status/provenance, shows persisted-build basis without restatement claim, separate missing-value/source/ambiguous feedback, correct comparative-line drilldown, and unmatched prior rows without a fake current zero. Legacy current-only payloads remain supported; A01/A02 preserved.
- Seven new UI cases; all145 frontend tests PASS, coverage96.51/88.21/95.48/97.50 (statements/branches/functions/lines), lint/typecheck/build/prod audit0 PASS. Work order `docs/work-orders/A03B_PERIOD_UI.md`; fresh-checkout T1/CI required. Excel/print and additional documented-basis workflows still OPEN; no official parity/matrix/source change claimed.

## 2026-12-03 — A03c: persisted periods reach all five export formats

- Base `ec8f33662d7a4c41ad24e4410ca860a1557a7abe` (#173 MERGED after fresh-checkout145 frontend tests and quality/Playwright/Hygiene PASS). Work order `docs/work-orders/A03C_PERIOD_EXPORTS.md`.
- Operational Excel preserves original four current columns, adds exact comparative rial/MR, years/basis/status and both periods' statement/version/line references. Print Excel has both MR values/years/status/basis/references. Word/PDF preserve existing paragraph rendering with explicit two-period labels/values and provenance, not an approved official tabular layout. Shared prior-only adapter never emits a current zero; absent/ambiguous source stays visible.
- 10 new cases; 33 period-export/legacy export/print tests PASS. Real synthetic build -> API -> export agrees on distinct periods; beyond-2^53 exact-rial Excel, Word XML, PDF text commands, 160-row multi-page PDF with embedded font/network guard, signed half-up and missing/zero exercised. Ruff/mypy PASS. Fresh-checkout full coverage and actual-head CI required before merge. Official 1403/1404 comparative reconciliation, additional authorised restatement/opening inputs and Windows visual review remain OPEN; no matrix/source/schema/dependency change.

## 2026-12-03 — A03c post-merge status synchronization

- Verified live #174 MERGED -> `440b2acb4ff6b7f9e697ce56c39bd125c6d55326`; Backend run47781415980 and Hygiene47781416003 passed on head `4b9a18da2f8e58c4f358a84c821bffb2d60ecc61`. Retrieved recorded T1 comment7476661118 (879 passed/1 skipped, coverage92.04%, domain98%); no new runtime test run claimed.
- Correct stale A03c awaiting-T1/CI status, preserve full-A03 open items and historical log. Scope: status/log/work order only, no financial/runtime changes. User asks for an open PR; leave this documentation PR unmerged. Prior implementation already merged, so no duplicate implementation PR. Work order `docs/work-orders/A03C_STATUS_SYNC.md`.

## 2026-12-03 — A03d: actual RTL period tables in Word/PDF

- Latest owner instruction resumes integration: #175 verified in fresh checkout, Hygiene PASS, merged -> `a8b7d4db5f866a6ecd8e8a0c55ed3892e4275db0`. Work order `docs/work-orders/A03D_TABULAR_PRINT.md`.
- Word uses RTL three-column tables with repeated headers and non-splitting rows; PDF uses real table cells with description rightmost, repeated year/unit headings, automatic page breaks and bundled font. Shared values/status/references retained, prior-only current stays missing, legacy single-period/note paragraphs unchanged. Reject mixed contracts, inconsistent years and unsupported basis/unit rather than silently mislabelling columns.
- Local: 40 period/table/legacy-print tests PASS; ruff/format/mypy services PASS. A temporary PyMuPDF validation install (no dependency-file change) rasterized a two-page Persian sample: first/last pages visually checked, repeated table heading and following note non-overlap observed. Word table XML RTL/header/value/source properties verified. Sample artefacts live only under /tmp, not Git. Windows Word/visual acceptance and official per-pack layout remain UNVERIFIED. Fresh-checkout full coverage/real-head CI required before merge; no source/schema/matrix change.

## 2026-12-07 — Five-phase completion work order and continuation

- Review baseline `source-data-cleanup` at `69533c010688c0e9150917a0a15f7fdf53904238` (#176). A01/A02 complete, generic persisted-period A03a–d merged, A04 extraction open, A05 awaiting financial evidence.
- Added the [five-phase work order](booklet/ARAM_COMPLETION_FIVE_PHASES.fa.md) and [ADR-047](adr/ADR-047-five-phase-continuous-delivery.md), with entry points for M0, the five roles, and recovery. No product code, source data or artifact changes.
- Next: verify current default/PRs, recover the first eligible Phase 1 item, and independently reproduce the PH1-01 approval refusal audit before fixing it. The PR records candidate-head review/CI and integration evidence.

## 2026-12-03 — PH1-01 durable approval refusal

- M0 recovered live accepted base `447a6790bc5618e215ca3d168cab4fbc9496c5ec` (#177), zero open PRs. Read active five-phase booklet and governing roles; sequential A1/B1/F1/D1 then independent fresh-checkout T1.
- A1 baseline HTTP regression FAIL: authenticated fixture approval returned422 and Draft, but a fresh SQLite session found0 approval audit rows (expected1). B1 fixes only explicit audited refusal commit; ordinary ApprovalError remains uncommitted. F1: existing422 detail contract unchanged, no UI changes. D1: nullable audit payload migration, opt-in retention only for structured fixture refusal (reason, statement IDs/versions, approved:false); no general audit-data exposure/retention expansion. Historical hash-only entries remain NULL; new retained payload content is hash-verified.
- Local four regression tests PASS plus26 initial approval/fixture tests PASS before additional negatives; mypy services PASS. Pending full T1/actual-head CI. No protected data or financial source changes. Next after PH1-01: PH1-02 immutable build lineage analysis/reproduction; do not mark phase1 complete.
- PH1-01 initial T1/CI CHANGES-REQUESTED: nine schema/restore assertions pinned to prior migration head, migration matrix itself PASS. Updated expected head without removing assertions and added historical-audit upgrade/downgrade/upgrade preservation regression. Scope reissued in work order; new-head T1/CI mandatory.

## 2026-12-03 — PH1-02a line-source snapshot

- Recovered live base `fa653ea3ee5606709cfd2a0254da75998a9e59bb` (#178 merged); PH1-01 fresh T1/CI PASS recorded on PR. No open PRs. Sequential A1/B1/D1/F1 with fresh T1 gate.
- A1 tests reproduced baseline old-line9007199254740993 source replaced with import2 amount250; legacy evidence lacked explicit status. B1 captures build-time note/config, mapping versions, source IDs/hash/sheet/row, exact amounts, import and adjustment evidence in nullable per-line JSON. Drilldown reads snapshot, never falls back to latest mappings/import; old NULL evidence unknown/accounts empty. D1 reversible nullable-column migration + schema-head assertions. F1 existing drilldown keys preserved, status/context additive; no frontend change.
- Local30 lineage/build/schema tests then3 snapshot cases PASS, mypy34services PASS. T1/full CI pending. Per-line source stability only: comparative-period pinning, comprehensive pack/manual-input manifests and stronger historical-version mutation guards remain next slices. No financial source/schema amount/rounding-policy changes. Rollback preserve captured evidence first. Next PH1-02b comparative binding reproduction/implementation after gate.

## 2026-12-03 — PH1-02b period presentation binding

- M0 live base `fd4d8804186fc87bb8b589d64253582fda5642e1`, #179 MERGED and no open PR. A1 baseline real-build tests FAIL: prior rebuild200->300 changed locked current, and late prior build filled earlier missing comparative. B1 captures shared period contract per built statement, defensive-copy reads, captured note identity for pairing. No numerical algorithm change.
- D1 nullable presentation column, legacy remains NULL; schema-head tests updated. F1 existing payload keys retained with additive period_binding; legacy Draft labelled unbound, protected legacy comparative status historical_binding_unknown and no inferred values. API/export collector remains shared. Test setup formerly relying on future prior build now builds prior first; missing-prior preservation/new-current refresh explicitly tested. Scope amendment recorded.
- Local43 binding/presentation/export/schema tests PASS, mypy34services PASS. Full independent T1/real-head CI pending. Comparative snapshot does not provide full pack/manual-input manifests or arbitrary historical Draft mutation guards; those remain PH1-02c. No financial source/dependency/tag/artifact change. Next after gate: historical snapshot write protection and manifest scope analysis.

## 2026-12-03 — PH1-02c1 protect captured evidence

- Live base `f7686ba075f694a95945dceeb4090bd5cd8b8ff1` (#180 MERGED), no open PR. A1 baseline13 regressions:12 unsafe ORM/raw SQL mutations not rejected,1 new-version/rollback positive passed. B1 adds persisted-snapshot ORM guards. D1 SQLite/Postgres triggers reject UPDATE/DELETE of captured lines/statements and INSERT into captured parent, including Draft; initial NULL/JSON-null capture remains permitted. Migration installs guards without altering stored evidence.
- F1 read contract unchanged. Legacy tests now insert genuine unsnapshotted records instead of erasing captured evidence. Local40 guard/lineage/period/schema tests PASS; explicit migrated SQLite raw-write probe PASS. CI migration matrix extended to execute same real-dialect probe after roundtrip, PostgreSQL result pending. Fresh T1/full coverage/actual-head CI required before merge. No source/financial data/dependency/tag/artifact change. Full manifest remains PH1-02c2; no phase1 completion claim.

## 2026-12-03 — PH1-02c2 evaluated-input manifest

- Live base `89fdf6b7677dc13e5c6708d2f1d50e720e513925`, #181 MERGED, no open PR. A1 baseline2 regressions FAIL: no retained build_manifest. B1 adds stable canonical exact JSON hash over evaluated ledger digest/count/imports/source references, note/mapping revisions, adjustment evidence, scope/sign/rounding contract and relevant engine-module hashes. Stream row JSON into digest, do not duplicate whole ledgers in every statement. Excludes generated statement/version IDs/timestamps so unchanged evaluated inputs produce stable attestation across rebuilds.
- D1 source modules absent in frozen package explicitly unavailable, no runtime source-file requirement; no dependency/schema changes. F1 additive API/export statement metadata, existing fields preserved. Ordinary statement_build does not directly consume ManualInput: records none, not all approved rows. Pack-install identity and adjustment-to-manual-input links unknown; effective configuration retained. Not a source archive or signature.
- Five local manifest tests PASS: stable rebuild/fresh session, >2^53 one-rial change/new digest, configuration change, canonical order, tampering, frozen-source absence and rollback; mypy35services PASS. Fresh full T1/actual-head CI pending. No financial source/tag/artifact change. Next phase1 transaction/concurrency audit and remaining pack/input linkage where actually consumed; do not mark phase1 complete.

## 2026-12-03 — PH5-01 Windows trial priority

- Owner prioritizes real downloadable Windows trial. Base `d17e30b209c1545467223e7fcd19df8a7fe8badb` (#182), no open PR. D1 adds per-user Inno installer and separate clean Windows T1 job; B1/F1 prerequisites: explicit isolated --demo seed from packs synthetic fixture (no credentials), authenticated shared saved-period API/UI, preserving shared web/desktop core. No financial-engine changes.
- Initial local seed/build/idempotence and saved-period API2 tests PASS, frontend build/lint PASS; fixed source to actual generated CSV rather than unsupported JSON. Windows build/Start Menu/restart/XLSX/drilldown and external-network denial are mandatory real-head CI gates, not yet claimed. Hosted-runner firewall/browser restriction is scoped offline simulation, physical disconnected customer VM NOT_TESTED. Installer unsigned; no release/tag. PH1-03a remains independent OPEN. Continuation in active PR as CI evidence resolves.

## 2026-12-03 — Trial delivered; PH1-03a stale-approval precondition

- #183 MERGED -> `187dc62c0e3d538eac00c3bd18b77a44107037b9` after final candidate33982cad fresh dedicated T1921PASS/2skip (coverage91.94/domain98), frontend146PASS and all real-head CI. Windows48067447416 build+separate installed Start Menu workflow PASS; installer artifact16171475250 EXE SHA256a082a93a6b43f417c74ebd065477715eb7cd7baa5a91d469afc208fdfb01b0a4; evidence16171211866. Earlier artifacts superseded. Scoped egress-restricted fresh runner, NOT physical air-gapped customer VM. Unsigned/no release/tag; GitHub artifact links accessible to user, sandbox Azure download host blocked. Shared API/UI preserved, no financial engine fork.
- PH1-03a base is that accepted merge. A1 baseline control-clean source-name edit changed input digest but approval still succeeded. B1 compares latest retained manifests to current evaluated inputs after mandatory controls, reconstructing documented adjustments/type scope; missing/invalid/stale -> explicit audited HTTP422 with durable reason/versions, never auto-rebuild. F1 existing response contract; D1 no schema/dependency change. Seven local cases PASS (source/config/import changes, legacy missing, unchanged/adjustment success, real HTTP fresh-audit/refusal then rebuild success); mypy37services PASS. Fresh full T1/actual-head CI pending. PH1-03b concurrent serialization remains OPEN, no phase1 completion claim. No protected financial sources changed.


## 2026-12-03 — WIN2-01 fresh-user onboarding candidate

- Owner prioritizes empty-company workflow before unified Excel and exact-installer upgrade. Named upgrade brief absent from workspace/remote; requested upload, do not invent its contract. Base #184 c7745d0; independent explicit onboarding work proceeds.
- Add Persian contextual help, authenticated XLSX blank/synthetic download, read-only year/error preview, strict revalidation before source registration, and automatic mapping refresh. Legacy tolerant upload unchanged. Windows script changed to new empty company/year -> UI download -> preview/import -> UI mapping -> statements/source/XLSX/restart; not yet executed on Windows.
- Local onboarding tests2 PASS (including invalid row leaves no source/ledger writes and sample full-code queue); frontend152 PASS/coverage gates, lint/build PASS; mypy38services PASS. Full backend run and independent T1/actual-head CI still pending. No protected financial data/schema/dependency changes. No new installer or upgrade acceptance claimed. Preserve previous exact artifact16172940949/hashc78fe2f… for later upgrade test. Missing brief blocks only document-dependent scope.

### WIN2-01 Windows selector and source filename correction

Actual-head run48093007572 built Setup but installed workflow FAILED on exact label lookup for the statement select. Use its accessible combobox role/name instead. Save the app download under its asserted suggested filename and reuse that same name for lineage verification. Previous build is not a passing delivery. Full Windows rerun and fresh-head T1 pending; no upgrade claim.
- Shared Playwright workflow also required preview before the now-disabled-until-valid import button. It now downloads the in-app synthetic sample, previews it and strictly imports before existing mapping/build/lineage/control checks; real-source parser/API coverage remains separate. Rechecked uploads: only older 12.md and completion-booklet PDF are present, not the requested Windows-upgrade brief.
- Final-head frontend CI annotation found Playwright downloads are stored at an extensionless temporary GUID: passing download.path() directly changes uploaded filename and bypasses XLSX dispatch. Browser test now uploads the downloaded bytes with the asserted suggested XLSX filename, matching Windows save_as behavior. No product-code change; previous full T1 applies only to head2665510; verify next actual head before integration.


## 2026-12-03 — WIN2-01 accepted; WIN2-02 exact installer upgrade candidate

- #185 merged -> a7f75efe7e014372e3d73f5826092a715793797c after final6d03533 fresh T1930PASS/2skip92.08/domain98 and frontend152PASS. All actual-head CI green including browser48099014419/backend48099014483/hygiene48099014658/Windows48099014390. Installer16184508345 SHA256a2ff8ec9ef9ebed0e8b1fce82485ad2efc7d8aa77da13340176af37904af30b7; evidence16187090072. Accepted fresh empty-company path, not upgrade.
- WIN2-02 independently exercises exact prior delivered artifact16172940949 with hash check, same default per-user path/AppId, old/new EXE Start Menu, same admin/preparer and own synthetic company/year/import/notes/mappings/retained statements/source/export. Read-only digests before/after and private runner backup; no uninstall. Version0.1.1; no schema/financial-rule/source changes. Snapshot unit test PASS; actual Windows and fresh T1 pending. Missing upgrade brief still blocks document-specific unified contract and numbering policies, not this explicit upgrade request.
- WIN2-02 correction: sqlite3 context managers commit/rollback but do not close handles; both temporary-test connections now use contextlib.closing plus transaction context, preventing Windows WinError32 during directory cleanup. Reviewed secret findings individually: upgrade_baseline.json SHA256 is the previously delivered EXE checksum (PR184 evidence), build_commit is its public Git object ID; only these two exact findings added as non-secret baseline entries. The verifier password is an explicitly synthetic CI-only credential for throwaway users, allowlisted on that assignment only. No scanner/plugin disable or wholesale baseline regeneration. Owner's latest message now supplies the full remaining Excel/identity/numbering/atomic-preview contract; no attachment dependency remains.


## 2026-12-03 — WIN2-04 operational mapping sample priority

- Owner points out missing per-section mapping example. Parked draft #187 CLOSED UNMERGED at a46ed95, review/recovery PR187#7526684437; seven real Codex architecture findings retained, suspended old T1 not counted as PASS. No lost proposal, no architecture acceptance. Continue separate operational mapping improvement from accepted #186 e835ce1 on the same fixed branch.
- Blank/sample XLSX with Persian Guide and selected Period, sample sourced from existing synthetic trial pack and compatible with ledger sample; in-app download failures/retry, read-only preview with sheet/row/column, strict revalidation before any note/mapping writes; legacy tolerant import untouched. Strict import is additive only, rejects conflicting existing destinations/metadata instead of implicit rewrite, and duplicate retry creates no extra mappings. Editable existing export remains downloadable; no claim of batch update/delete or identity migration.
- Local14 new mapping cases +16 existing mapping cases PASS; frontend156PASS/coverage/lint/typecheck PASS, mypy39services PASS. Installed Windows journey now downloads and imports mapping sample through UI instead of manually mapping four accounts; not yet run on this head. Fresh full T1/actual-head CI required before acceptance. No canonical source/schema/version change. Notes/subnotes per-section samples and unified contract remain open; no claim every section is complete.


## 2026-12-03 — WIN2-05A reference catalog, staged implementation

- Remote accepted base #188 b6a51a72af403efc0c0c024f5bb7694467685c97 verified. Source PDF edition1405,81pages SHA2563c609e574883b252248d839bd1340ec9232a49d008a58c48a4d13143d19129aa unchanged; minimum disclosure/additional headings permitted per p4. Company1404 and synthetic demo are not authoritative substitutes.
- Data-only49 root topics/24 selected named children with stable keys, parent/page/source label and empty assigned numbers. Offline browse/search/reference-only Excel export; existing-note ID selection removes repeated note creation for multiple accounts. Not complete subnote coverage, current/noncurrent classification, activity editing, numbering or import activation. No financial auto-mapping, no financial rules/DB migration/cutover. Identity proposal #187/seven findings remain pending.
- Local4 backend tests PASS, mypy40services PASS, frontend161PASS/coverage96.85statements86.77branches, lint/typecheck PASS. Fresh-checkout T1/full backend/actual-head CI and Windows bundling not yet verified. Recovery: work order WIN2-05_REFERENCE_CATALOG.md; continue gates and do not call partial browse/export the completed requested workflow. No new Setup/release delivered.
