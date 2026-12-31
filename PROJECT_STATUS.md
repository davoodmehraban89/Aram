# Aram Project Status

> Canonical status entry point. Update this file in every meaningful pull request. Always fetch the live accepted-branch head before acting; a committed snapshot is not a substitute for GitHub remote evidence.

## Active execution and continuation

**Accepted base — 2026-12-31:** `source-data-cleanup` at `c312b151cd6d4b6010498158ea76310ce6c3d7c7`; Stage 3A (#228) is merged. It supplies the pure signed-rial transfer domain only; it is not persistence, UI activation or financial acceptance.

**Audit remediation A03 — single statement allocation:** PR [#223](https://github.com/davoodmehraban89/Aram/pull/223), branch `codex/aram-a03-single-statement-allocation`, exact head `2f779006d198f184c6303ffe040f454355aa225e`. Fresh-checkout allocation T1 PASS on this head; Ruff/format/Mypy, Repo Hygiene, SQLite/PostgreSQL migration round-trips and Windows installed/upgrade T1 PASS. Codex review: no major issues. The code head `c0d07b2` had the full Backend CI test/coverage/dependency gate in progress; the docs/workflow-only head `2f77900` is awaiting its exact-head rerun. The independent allocation T1 and all other gates passed on `c0d07b2`. Workflow path selectors now include future auth (#224), Source XLSX (#229) and persisted-transfer (#230) T1s; those execute only when their exact paths change.

**Audit remediation A04 — legacy write authorization:** PR [#224](https://github.com/davoodmehraban89/Aram/pull/224), exact head `d7cf024eb1ecaeaca96be1578de264a28540ea6d`, based on accepted `c312b15`. Backend full tests/coverage/dependency gate, SQLite/PostgreSQL migrations, Windows installed/upgrade and Repo Hygiene PASS; exact-head Codex review found no major issues. The independent authorization T1 script is present, but its previous fresh-checkout job skipped because the old workflow did not select auth-only paths. It will run against the updated base workflow after #223 integration. Shared status/log serialization remains sequential.

**Stage 4A — Source XLSX serialization:** PR [#229](https://github.com/davoodmehraban89/Aram/pull/229), exact head `9a7dc39ca565dec21d6c437d20b28c412b8c0d1f`, based on `c312b15`. Backend full tests/coverage/dependency gate, Ruff/format/Mypy, SQLite/PostgreSQL migrations, Repo Hygiene and Windows installed/upgrade PASS; exact-head Codex review found no major issues and five inline findings were addressed. Its serializer T1 script is present but was not executed by the old workflow selector; #223 adds the exact source-export path selector. Re-run after the updated base is active.

**Stage 3B — persistent partial transfers:** PR [#230](https://github.com/davoodmehraban89/Aram/pull/230), Draft, branch `codex/aram-1404-stage3-persistence`, current head `552849d6bc476c67f13d725eef9eaf45e89d3e08`. Its PR base snapshot is `6a42b11`, one accepted Stage 3A commit behind current base `c312b15`; it overlaps #224 in `statement_api.py` and is serialized behind #224. The candidate now has signed-minimum SQLite trigger coverage, strict exact-rial API parsing (integer or ASCII decimal string; reject booleans/floats), fractional-rial database-trigger rejection, and a standalone temporary-SQLite persistence T1 script. Exact-head CI and fresh-checkout T1 are pending; the T1 selector is prepared in #223. No integration until the shared API guards are preserved and exact-head gates pass.

**Protected data and acceptance:** no canonical workbook/PDF, `data/`, `samples/`, database, financial source values, release artifact or signed installer was changed or published in these candidates. Physical offline customer VM remains NOT TESTED. Financial acceptance remains separate and is not claimed.

**Current WO-A status:** #206 accepted after API evidence. Task A merged as
[#216](https://github.com/davoodmehraban89/Aram/pull/216) at
`0d8fbe7aea302f5f85bbf294777cf4d26b607e2c`; Task B merged as
[#217](https://github.com/davoodmehraban89/Aram/pull/217) at
`6bad2e5f29717403c4e956b597f28b89e11eb27b`. Task C merged as
[#219](https://github.com/davoodmehraban89/Aram/pull/219) at
`f1018d8a53a30d5b30a89aa4683e24f8a9ab7b4c`; its
[1404/1403 reconciliation](docs/reconciliation_1404.md) is delivered, but
financial acceptance remains open because missing statement detail leaves the
full unexplained differences indeterminate.

**Owner-directed 1404 source workflow:** Stage 1 accepted and merged [#220](https://github.com/davoodmehraban89/Aram/pull/220) at `0d03ae6551733a35e4ec92772954fc306e0897f8` (tested `5cc51a18e0d1b9e1f89ca495d35a1f6a2694a48c`, 10/10 CI, backend 1294 PASS/108 skip, frontend 201 PASS, mapping T1 14 PASS/6 skip; 13 protected files unchanged).

Stage 2 has been decomposed into three sequential reviewable slices. The original combined implementation is preserved on backup branch `codex/aram-1404-stage2-full-1ea1ad` at `1ea1ad27b6695caa955d21226f3b18e235741f63`; its diff exceeded the repository's ~1,500-line per-PR guideline. Exact line totals and per-file statistics for each current PR are maintained in the GitHub PR body.

- **Stage 2A — parser and mapping resolution:** accepted and merged [#221](https://github.com/davoodmehraban89/Aram/pull/221) at `d5a153781d9cf7b5276ebf702a17e26aaf4b28bb` on 2026-12-29T09:45:03Z. Exact-head test and review evidence: https://github.com/davoodmehraban89/Aram/actions/runs/52340508508 and PR acceptance comment. All 13 protected blobs unchanged.
- **Stage 2B — persistence and transaction safety:** [#226](https://github.com/davoodmehraban89/Aram/pull/226), branch `codex/aram-1404-stage2b-reviewable`, reconciled to `d5a153781d9cf7b5276ebf702a17e26aaf4b28bb`. Includes versioned source persistence, immutable receipts and preview guards, exact numeric code derivation, idempotency, migrations and rollback protection. Prior head `ee20998ac95e92a9dfcd2e7774c34e1cc94464c6` passed full-volume T1: 131,229 valid rows persisted, 131,057 matched, 103 incomplete, 69 unmatched, zero ambiguous; exact amount totals reconciled. Fresh reconciled-head gates and review pending.
- **Stage 2C — API and normal UI:** next sequential PR after 2B; includes authenticated upload/preview/confirmation, source-row browser, frontend flow, and installed-app integration. UI review notes to resolve in this slice: show note number, note title and subnote title separately in preview samples; explicitly mention incomplete mapping in the acknowledgement text; expose skipped-row and mapping-status counts in version history; make any capped diagnostic samples visibly marked as truncated. Not yet opened.

The preserved full candidate's full-volume evidence remains separate from Stage 2A acceptance: its full SQLite import persisted all 131,229 valid 1404 rows; independent signed-rial totals matched exactly (opening 0; debit and credit each 8,119,188,965,409,479; period turnover 0; closing 0). PostgreSQL exact-rial import/replay/concurrency, frontend 218 unit tests + 8 Playwright E2E, and Windows fresh-install/in-place-upgrade T1 also passed on that preserved combined candidate. These results are evidence for the original combined candidate only, not acceptance of Stage 2B/2C.

**Security gate — temporary ADR-054 control in Stage 2A candidate:** Backend CI reports transitive Pillow 13.0.0 / CVE-2026-137940 (fpdf2 dependency). The upstream advisory currently lists no patched PyPI version; repository code search found no `ImageMath`, `PIL.ImageMath` or `from PIL import` usage. This is not a claim that Pillow is patched. The candidate runs pip-audit in JSON and accepts only this exact single finding with an empty `fix_versions`; any other finding, changed version, malformed/offline audit, published fix or disappearance of the advisory fails closed and forces removal of the exception plus a Pillow upgrade. No runtime dependency/version changes. Stage 2A is integrated; Stage 2B remains subject to reconciled-head acceptance and Stage 3 partial transfer remains blocked on Stage 2 acceptance. Exact code-test Windows trial artifact SHA-256: `5397df17b046c78859aedd1f243be726d0bfea7ecf6066ed08421eb9c5fe3af2`; it is unsigned, not a release. A physical offline customer VM remains NOT TESTED. Financial acceptance remains open. WIN2-04F remains a separate UI scope.

**WIN2-03D accepted #194:** squash564c089625554b9f21ac7e22541b119cc3d10b2a (remote merge2026-12-09T07:07:40Z), exactbc55d9eb813c742d9102f3a35e1c9b1c8d0b5efd. Fresh independent1025PASS/16skip584.99s91.86%/domain97%, frontend162PASS coverage/lint/types/build; realSQLite/PG identity27PASS/1syntax-specificskip. All7CI PASS backend48247444922/hygiene48247445019/Windows48247444912; Codex7543081343 clean, verdict7543299354. Three valid review issues fixed (source-order compaction, exact JSON numbers, selected-sibling-only renumber). Pure preview accepted, not normal-app UI/apply/activation; prior194pending wording below is superseded.

**WIN2-03E accepted #195:** squash8baf75561ea4948f86fd2ae4f526eec3cf73a0aa (remote2026-12-09T07:53:41Z), exacta13e6a181c034bb9603ea3b3d1b8ab8cf713fdef. Fresh independent1030PASS21skip571.09s91.89%/domain97%, frontend162PASS coverage/lint/types/build; separate realSQLite/PG+planner52PASS1syntax-specificskip. All7CI PASS backend48249793066/hygiene48249793028/Windows48249793041; Codex7543412215 clean, verdict7544320302. Read-only retained bridge accepted, not live-source attestation or completed normal-app editing.

**WIN2-03F accepted #196:** exact e8685522ba5c8bdaa78f9cb1a5a11b0935dfb5f6, squash2e5830ae3e2d5f9ed8e37caad6c65474ade6db6c; fresh independent1038PASS29skip577.08s91.89%/domain97%, frontend162PASS/lint/types/build; separate realSQLite/PG96PASS1syntaxskip43.29s. All7CI PASS backend48258152219/hygiene48258152184/Windows48258152116; external review7544721791 clean, final verdict7544942528. Transactional draft-only sidecar accepted, not default runtime/UI/financial activation.

**WIN2-03G accepted #197:** tested91ddfa3ffe3551572ffeeba8a28e6074f974f778, squashc4f37e8d3b5bfa14fc436910b2dba1a308ef955d (remote2026-12-09T10:42:46Z). Fresh independent1051PASS42skip627.40s91.69%overall/domain97%, frontend162PASS/lint/types/coverage/build; actualSQLite/PG+planner/ingestion/schema124PASS4dialect-specificskips82.71s. All7CI PASS backend48281374366/hygiene48281374162/Windows48281374173; current external review7548098598 clean after validP14854988352 reproduced/fixed (UPDATE OR REPLACE incumbent conflicts). Final verdict7548381243. Explicit internal immutable source seal/DB raw writer refusal accepted, NOT normal-app/financial activation. Plain capture does not seal; draft sidecar editing survives. Source pre-put exclusion and explicit shared CAS orphan-retention/retry policy, not externally atomic receipts. Pack/source-byte attestation, exclusive restore, versioned build/status and unifiedExcel remain OPEN. Reconciled385451b identical tested tree.

**WIN2-03H candidate:** normal NotesManager opens clearly labeled opt-in authenticated draft editor; explicit capture only, insert/move/delete/update and sibling-only numbering previews with Persian child/formula/mapping blockers. Server actor from auth; admin/preparer mutations, reviewer reads/previews only; strict bounded command models, no client graph/config/row IDs. Uses accepted capture/preview/apply/immutable receipts, not parallel persistence. Request key+exact command survive lost response/remount in per-user/year sessionStorage; keyed editor clears state on year change. Historical graph/evaluation read-only; actual engine row/formula UUID destinations and exact rial visible. No public seal/default financial activation. Local6API cases PASS realSQLite/PG; frontend unit/coverage/lint/types/build PASS; actual Chromium+FastAPI UI insert7/8→move→blockeddelete→alloweddelete→reload/history preserves9007199254740998 and target IDs. Review1984856295104/5122/5126 fixed (definitive rejection recovery, exact-owner pending cleanup, reviewer preview). New local UI9focusedPASS/frontend173PASS; first fullT1 stopped for fixes, not accepted. Second review4856393173 fixed inside-transaction capture Draft-status guard; protected empty periods cannot create sidecars. Local10APIactualDBPASS/UI10focusedPASS; second fullT1 stopped for correction, not accepted. Fresh final-head fullT1/CI/review PENDING. Work order WIN2-03H_AUTHENTICATED_DRAFT_EDITOR; checkpoint197tests not repeated as new acceptance.

**WIN2-03C accepted #193:** squash `1adc4f4bf4239fd5a09c5edc5da224a916ac1059`, merged2026-12-09T06:34:42Z; exact tested `9e94693a0cd97461b6005dd39663b06057d9a3de`. Fresh independent T1:1010PASS/16skip578.21s91.84%/domain98%; real SQLite+PG27PASS/1dialect-specific skip; frontend162PASS coverage/lint/types/build. All7 exact-head checks PASS (backend48243074211/hygiene48243074239/Windows48243074229); Codex7542430046 no major issues after five valid findings fixed; verdict7542643740. Narrow capture-time locking and explicit production-engine revision preview accepted, NOT all-writer cutover, normal-app editor or final Setup. Earlier draft193/pending entries below are superseded.

**Stage2 started immediately — WIN2-03D:** pure immutable numbering/editor preview contract,9synthetic tests and strict mypy24domain PASS locally. Insert/move/delete/update, separate qualified parent/child addresses, keep numbers by default/explicit proposed renumber, dependency/mapping blockers and lossless unknown config. No DB apply/API/UI/activation yet; actual persisted-graph adapter, shared revision/digest apply, all-writer guards/races and normal NotesManager editor remain implementation gates. See work order WIN2-03D_NUMBERING_PREVIEW. Candidate requires independent exact-head T1/CI/review before its own integration; do not infer that193 acceptance covers new planner.

**WIN2-03C draft #193:** accepted base192 `2aa8c50c619bc678f8a20b614c54dec4115fab29`; checkpoint `99c9ec1e0a935e524e1c57d985bb80c1ee4b38c0` preserves local work. Additive immutable UUID registry/revisions, server-only UUID binding codec, explicit revision evaluation through production note engine (not implicit activation). Insertion7/8→old8 becomes9 retains original destination and exact9007199254740998; arithmetic-only edit retains target. Real SQLite/PG capture locks, late rollback/retry, concurrent captures/legacy writer tests. Current full T1/actual-head CI pending; no financial cutover or phase2 completion. Fresh candidate/base environments pass domain23 and services42/41; old12mypy errors reproduced only in venv importing `/tmp/aram-delivered-upgrade-t1`, NOT evidence of current code errors. See work order for import paths/commands. #192 is merged; historical pending192 wording below is superseded.

**WIN2-06 upgrade-baseline candidate:** accepted base19188b9eb6185ed6cb48c3fad92ffe9b626a4861363. Correct fixed-first-installer baseline340e48 to exact most recently actually delivered188 installer7e2ba70 artifact16200815096/run48130644278/hash9934a0177727d8412e6b606bfcd8da50bb433cf910f98b8c640159fcb9029932. Workflow dynamically reads manifest, validates artifact/run/head against GitHub before download, hashes actual old EXE, and records upgrade_from in evidence. Local2snapshot/baseline tests PASS; actual-head installed upgrade and fresh T1/CI pending. This is independent upgrade evidence, not completed numbering/activation/Excel. Next identity scope: persisted revisioned parent/row/config identities, bridge/backfill/dry-run/reconstruction, then all-writer token/locks + both-dialect races before cutover. Do not treat read-only probe as deployed fix.

**WIN2-03B accepted only as isolated probe:** #191 squash88b9eb6185ed6cb48c3fad92ffe9b626a4861363; actual7c01e00 fresh996PASS/2skip604.04s92.22/domain98/frontend162PASS/all7applicableCI PASS. Actual Codex receipt7529665183 no major issues on bounded code; earlier quota blocker superseded, NOT full migration/cutover approval. Final T1 PR191#7529938524. Prior candidate wording below is historical/superseded; all seven persisted/runtime gates still OPEN.

**WIN2-03B corrected binding-probe candidate:** from accepted190 f08050b0f00e53dee1dc3657f0c05157d4519194. Actual legacy DB/evaluator synthetic test reproduces mutable-number retarget105→905, read-only stable-bound in-memory graph retains105 and original snapshot. AST references bind note+row IDs, qualified root/subnote grammar distinct, unchanged calls preserved on arithmetic edits, ambiguous duplicates require per-call choices. Every legacy ID and whole configuration retained;26focused tests/mypy23domain41services PASS locally. NO schema/API/financial-engine cutover, migration, all-writer locks or numbering feature. Requires quiescent DB, not a concurrent financial attestation. External required architecture review currently blocked by Codex service usage limit (PR190#7528871928); keep draft/unmerged, not approval. Full fresh T1/actual-head CI pending. Follow work order WIN2-03B_BINDING_PROBE; all seven findings retain explicit OPEN persistence/locking gates in corrected PROPOSED ADR048.

**WIN2-05B accepted:** #190 squashf08050b0f00e53dee1dc3657f0c05157d4519194; exact9378134 independent970PASS/2skip602.20s92.24%/domain98/frontend162PASS/all9CI PASS, final verdict PR190#7529479448. Installed frozen offline catalog navigation/search/Excel actually PASS on Windows48145380321, exact upgrade PASS; artifact16207567598 EXE SHA2565205acf1345d087830e032960870e934f9577a9e5bad80edd37a7596ec918cac from CI manifest, fresh16207318019/upgrade16208502824. Not local-download hash or physical customer VM acceptance. Previous candidate wording is superseded. No full user-workflow completion claim.

**WIN2-05B navigation candidate:** base accepted #1892540db7874ae4f54c89f97d3c9eb8996990564ce. Adds source-page-backed current/noncurrent BS navigation, overlapping-topic memberships without duplicate identities, nested named disclosures and explicitly nonadditive table dimensions;50roots69named27components2axes. Existing installed Windows journey gains catalog browse/search/reference-export assertions. Local24 catalog tests PASS, frontend162PASS/coverage/lint/types PASS; full T1/actual-head CI pending. Still no activation/renumber/subnote mapping/unified Excel cutover. Next address #187 seven findings and real legacy/evaluator before/after evidence; do not flatten analytical dimensions into statement lines.

**WIN2-05A accepted:** #189 squash2540db7874ae4f54c89f97d3c9eb8996990564ce, reviewed source head7600c0a, independent951PASS/2skip92.10%/domain98/frontend161PASS; all9CI PASS including Windows fresh/exact upgrade. Final verdict PR189#7528702086. Artifact16203214908 exists; local download EOF, no new locally verified Setup delivery. Previous candidate wording below is historical/superseded.

**WIN2-05A reference-catalog candidate:** from accepted #188 b6a51a72af403efc0c0c024f5bb7694467685c97. Offline catalog50 root topics +24 explicitly partial named children, source PDF1405 SHA/page provenance, blank assigned numbers and reference-only XLSX; mapping can reuse an existing note ID rather than repeatedly creating notes. No automatic financial mapping, new-year initialization, renumber or catalog activation/import. Source review corrected omitted proposed-dividends root50 at PDFp79 and borrowing root title/start at p55; previous49-root claim is superseded. Final-head5 focused backend tests PASS; full gates must rerun. Local backend4 earlier tests PASS; frontend161PASS/coverage, lint/types PASS; mypy40services PASS. Full fresh T1 and actual-head CI pending. Next: finish source/parent coverage, recover #187's identity/numbering proposal and address seven findings before editable activation/subnote mapping/unified atomic Excel. Not a complete delivery of the owner's workflow; current/noncurrent group navigation and activity-specific breakdown editing still OPEN.

**WIN2-04 accepted:** #188 squash b6a51a72af403efc0c0c024f5bb7694467685c97; exact-head7e2ba70 fresh T1946PASS/2skip, frontend156PASS and all CI including Windows fresh/exact upgrade PASS; final evidence PR188#7527261319, checkpoint#7527281682. Latest delivered installer artifact16200815096, EXE SHA2569934a0177727d8412e6b606bfcd8da50bb433cf910f98b8c640159fcb9029932. The candidate wording below is historical, superseded by this accepted record.

**WIN2-04 mapping onboarding candidate:** owner explicitly prioritizes missing per-section sample/template. Accepted base e835ce18c8cfc2142d9fca3066d6102abc7ec20f (#186). Adds in-app blank/synthetic mapping XLSX with Persian Guide/Period, matching ledger sample, read-only diagnostics and additive strict all-row validation/import; legacy tolerant mapping endpoint unchanged. Local30 related backend tests PASS, frontend156PASS/coverage/lint/typecheck PASS, mypy39services PASS. Fresh T1/actual-head Windows/CI pending. No new installed feature or Setup delivered yet. Notes/subnotes section downloads and unified Excel remain OPEN.

**Architecture checkpoint:** draft #187 parked CLOSED UNMERGED at a46ed95aa181f6967a3a7006856aa21be29cc1ca (PR187#7526684437) to keep the immediate mapping fix separate on the fixed branch. Actual Codex review returned seven unresolved findings: version parent membership, legacy identity grouping ambiguity, lossless config, qualified subnote addressing, local row bindings, AST call-site preservation on edits, all-writer locking. Proposal and review remain recoverable there; no migration/cutover accepted. Resume by recovering that exact proposal and addressing findings with evaluator/DB before-after evidence; do not describe Codex summary as approval.

**WIN2-01 MERGED #185 -> a7f75efe7e014372e3d73f5826092a715793797c:** Final evidence in PR185#7522787312 supersedes pending wording below. Final head6d03533 T1930PASS/2skip92.08%/domain98, frontend152PASS; all actual-head CI including Windows and browser PASS. **Remaining contract clarified:** latest owner message is authoritative for unified Excel, stable note/subnote identity, safe numbering and atomic preview/apply; no attachment blocker. **WIN2-02 candidate:** exact previous-installer upgrade test, version0.1.1; not yet verified or accepted.

**WIN2-01 historical implementation checkpoint:** fresh-user in-app guide, downloadable parser-ready blank/synthetic ledger, read-only diagnostics, opt-in strict upload and mapping refresh. Base #184 `c7745d046485d138ae0a6c5ef5b611fb1d86a53d`. Local onboarding API tests2 PASS; frontend152 PASS with coverage gates, lint/typecheck/build PASS; mypy38services PASS. Full backend run, fresh-checkout T1 and actual-head Windows/CI pending. Windows scenario now creates an empty company/year and uses the app-downloaded XLSX rather than the seeded period; execution is not yet verified. Requested upgrade brief is absent; unified Excel/note identity/numbering/migration and real in-place upgrade are not claimed. Exact previous installer remains artifact16172940949, EXE SHA256c78fe2f4d9fb34c32774aba49b76803eabed454f758af9b646859c8b7ac68148. See [work order](docs/work-orders/WIN2-01_FRESH_USER.md). PH1-03a was accepted in #184; PH1-03b remains open.

[Five-phase Aram completion booklet](docs/booklet/ARAM_COMPLETION_FIVE_PHASES.fa.md) · [ADR-047](docs/adr/ADR-047-five-phase-continuous-delivery.md). This section and current GitHub evidence determine the next work. Historical program tables remain below.

| Phase | Checkpoint at activation | First unmet outcome |
| --- | --- | --- |
| 1 · baseline and atomic controls | Five-role audit at `69533c0`; A01/A02 complete | PH1-01 merged; immutable build lineage and transaction gates remain. |
| 2 · complete financial engine | A03a–d merged; A04 reprobe and A05 evidence recorded | Four operational statements, controlled notes and official comparative reconciliation. |
| 3 · user workflow and outputs | React and five exports shipped; generic RTL tables merged | Reopen existing period after restart, workflow completeness and pack-specific output parity. |
| 4 · robustness and recovery | SQLite/PostgreSQL CI and synthetic second company available | End-to-end recovery, role/company isolation and measured scale. |
| 5 · installation and acceptance | PyInstaller recipe and Linux PDF visual sample available | Reproducible candidate artifact, clean Windows acceptance and final integration evidence. |

**PH1-01 MERGED:** [#178](https://github.com/davoodmehraban89/Aram/pull/178) -> `fa653ea3ee5606709cfd2a0254da75998a9e59bb`; fresh T1 894 passed/1 skipped, coverage92.06%/domain98%, actual-head CI PASS (runs47877437073/47877437079). Durable HTTP422 reason/versions verified.

**PH1-02a MERGED:** [#179](https://github.com/davoodmehraban89/Aram/pull/179) -> `fd4d8804186fc87bb8b589d64253582fda5642e1`; fixed line-source evidence, fresh T1 897 passed/1 skipped, coverage92.10%/domain98%, actual-head CI PASS (47982665489/47982665427).

**PH1-02b MERGED:** [#180](https://github.com/davoodmehraban89/Aram/pull/180) -> `f7686ba075f694a95945dceeb4090bd5cd8b8ff1`; bound comparative presentation, T1 901 passed/1 skipped, coverage92.12%/domain98%, actual-head CI PASS (47989724436/47989724625).

**PH1-02c1 MERGED:** [#181](https://github.com/davoodmehraban89/Aram/pull/181) -> `89fdf6b7677dc13e5c6708d2f1d50e720e513925`; captured evidence guarded in ORM/SQLite/PostgreSQL. T1 914 passed/2 skipped, coverage92.06%/domain98%, actual-head CI and both dialect behavior probes PASS (48008445166/48008445229).

**PH1-02c2 MERGED:** [#182](https://github.com/davoodmehraban89/Aram/pull/182) -> `d17e30b209c1545467223e7fcd19df8a7fe8badb`; evaluated-input attestation, T1919 passed/2 skipped, coverage92.08%/domain98%, actual-head CI PASS. Pack origin/indirect input links remain explicit unknown.

**Windows trial delivered (PH5-01 scoped):** [#183](https://github.com/davoodmehraban89/Aram/pull/183) -> `187dc62c0e3d538eac00c3bd18b77a44107037b9`. [Installer ZIP](https://github.com/davoodmehraban89/Aram/actions/runs/48067447416/artifacts/16171475250), EXE SHA256 `a082a93a6b43f417c74ebd065477715eb7cd7baa5a91d469afc208fdfb01b0a4`, candidate `33982cadf58e09880e1ccb9e5e582506e216101f`, base `d17e30b209c1545467223e7fcd19df8a7fe8badb`. [Windows installed-app T1](https://github.com/davoodmehraban89/Aram/actions/runs/48067447416) PASS: Start Menu, synthetic BS/IS, lineage/XLSX/restart/reopen with app/browser egress restricted. [Evidence](https://github.com/davoodmehraban89/Aram/actions/runs/48067447416/artifacts/16171211866). Unsigned, Actions retention30days; physical disconnected customer VM NOT_TESTED. Trial not for financial approval; shared saved-period API/UI and financial core retained.

**PH1-03a in progress:** [Freshness guard](docs/work-orders/PH1-03A_APPROVAL_FRESHNESS.md) refuses approval when evaluated inputs differ from latest attestation, with durable HTTP422 reason/versions and unchanged Draft. Baseline regression reproduced then seven local cases PASS. Fresh T1/CI pending; source/approval race serialization remains PH1-03b, not solved by this precheck.

**Resume:** fetch the actual default branch and open PR list. Start Phase 1 at the first unmet outcome above unless the live PR/CI evidence shows that it has advanced. Record the next executable action in the active PR or append-only log. The six C-01 rows and tax evidence gap remain period-specific.

## Prior corrective booklet (A01–A05)

Verified integration baseline before A03d: `a8b7d4db5f866a6ecd8e8a0c55ed3892e4275db0` ([PR #175](https://github.com/davoodmehraban89/Aram/pull/175), MERGED); fetch remote before new work. [Acceptance ledger and A03 trace](docs/analysis/A03_PIPELINE_TRACE.md).

| Task | Evidence / current state | Remaining work | Integration |
|---|---|---|---|
| A01 exact rials | BigInt display; 129 frontend tests; fresh-checkout T1 and CI | No open A01 code item | MERGED #167 → `2fc5c53` |
| A02 download lifecycle | 138 tests; actual transport success/500/retry/401/network; T1 and CI | No open A02 code item | MERGED #168 → `5e2ec27` |
| A03 comparative pipeline | API/JSON #172, web #173, all five exports #174, generic RTL Word/PDF tables #176; independent T1 889 passed/1 skipped on #176. | Authorised restatement/opening, official comparative validation, pack-specific print layout, Windows visual review and immutable lineage. | PARTIAL overall; A03a–d MERGED through `69533c0` |
| A04 source extraction | [86-cell reprobe](docs/analysis/COUNTERPARTY_REPROBE_1404.md), corrected residual coordinates; backend 860 PASS/1 skip | Independent account-selection/netting/rounding basis; no layout published | Audit MERGED #170 → `4721ec3`; extraction OPEN |
| A05 financial evidence | [Six-row decision package](docs/analysis/A05_DECISION_PACKAGE.md); source/refusal/audit reproduced | Authorised source correction/decision and tax-year/type/unit bridge | Technical package MERGED #169 → `26e9e8b`; financial resolution BLOCKED |

- Q10g is **VERIFIED_AND_MERGED**, [PR #166](https://github.com/davoodmehraban89/Aram/pull/166) → `cd8a329bb38ee583ae295b4cbf5dbf3eca5d8880`. [Backend CI](https://github.com/davoodmehraban89/Aram/actions/runs/47758057524) and [Repo Hygiene](https://github.com/davoodmehraban89/Aram/actions/runs/47758057619) passed on its PR head. The [209-cell tax witness](docs/analysis/TAX_GRID_20_2.md) proves Q44/S44 closing totals only; assessment-year allocation remains open.
- A03c merge/check evidence: [Backend CI](https://github.com/davoodmehraban89/Aram/actions/runs/47781415980) and [Hygiene](https://github.com/davoodmehraban89/Aram/actions/runs/47781416003) passed on PR head `4b9a18da2f8e58c4f358a84c821bffb2d60ecc61`, not a claimed new run on the squash commit. [Recorded T1 verdict](https://github.com/davoodmehraban89/Aram/pull/174#issuecomment-7476661118); test counts are prior verification evidence, not rerun by this status-only update.
- No source values or matrix scores changed by A01/A02/A04/A05. Windows/offline visual acceptance remains UNVERIFIED.

## Repository baseline

- Repository: [davoodmehraban89/Aram](https://github.com/davoodmehraban89/Aram)
- Accepted branch: `source-data-cleanup`
- **Verified accepted baseline before A01: `cd8a329bb38ee583ae295b4cbf5dbf3eca5d8880`** — PR #166 squash, confirmed via GitHub. This is a dated baseline, not a promise that the remote will stay unchanged. Matrix 1404: (الف) **1009/3485 = 28.95%**, (ب) **1032/5357 = 19.26%**, tested current statement cells **28/28**. Matched note cells: (ب) **344 ledger-derived + 660 fixture-transcribed = 1004**; (الف) **337 + 644 = 981**. Historical Q1–Q10 implementation details remain in `docs/PROJECT_LOG.md`; these figures do not establish real-period approvability.
- **Open backlog FULLY finalized (0 open PRs, 0 open issues):** all 55 historical PRs (#22–#92, Oct–Nov, all drafts) and all 18 open issues were disposed against the accepted baseline. The only actionable defect not already covered — malformed-Unicode password handling (draft #92, whose Argon2-era `password_security.py` target no longer exists) — was **ported** to the current PBKDF2 path (`services/users.py`) plus a sanitizing `RequestValidationError` handler (`main.py`) and merged as **#140**. The rest were closed with reasons: superseded by booklet 2/2.1/3 (R1–R6, Q0) and the Q1…Q8 plan; NO-GO #82/#88/#89; docs/governance superseded by ADR-033/034/037 + booklets 2.1/3.1. Issues: Gate-3 blockers superseded, V1 integrity/mapping/schema items addressed, Phase-5 proposals folded into Q1/Q4/Q7/Q8. Next: continue Q1…Q8 without stopping.
- **Release tag `v1.0.0`** remains `a17da671ce1fef2415ce56ebec87b69da6ebb603` (verified via GitHub tag ref during A01). No tag or release operation is authorised by this task.
- CI evidence above is explicitly on PR #166 head; it must not be relabelled as a run on the squash commit. Each new corrective PR needs checks on its own real head.
- Product objective: a controlled, auditable accounting and financial-statement workflow that preserves canonical source data.
- Authoritative work orders: booklet 1 v1.0 ([`docs/booklet/BOOKLET_v1.0.md`](docs/booklet/BOOKLET_v1.0.md), ADR-025) and **booklet 2 v2.0** ([`docs/booklet/BOOKLET_v2.0.md`](docs/booklet/BOOKLET_v2.0.md), ADR-027 — course correction + general-platform architecture; supersedes conflicting parts of booklet 1). Integrity anchored by SHA-256 in [`docs/booklet/MANIFEST.json`](docs/booklet/MANIFEST.json). **Governing now: booklet 2.1** (owner message 2026-12-04; no markdown copy is committed because the agent holds no byte-exact original — the owner's text is authoritative, see `MANIFEST.json`). It closes only the remaining gaps and takes precedence over booklets 2 and 1, whose other sections stay valid. Work is split into **R1…R6**, one PR each, ≤1,500 lines excluding tests/data; security/control defects may not be deferred. **Governing now: booklet 3 v1.0** (owner message 13 آذر 1405 / 2026-12-03; ADR-038) — statements & notes as versioned packs, phases **P0…P9**, cell-by-cell golden matrix as the only progress metric; supersedes conflicting parts of booklets 2/2.1, whose other sections stay valid. **Governing on conflict: booklet 3.1 v1.0** (owner message 14 آذر 1405 / 2026-12-05, post-#135 correction) — mandatory **Q0** fixes (note 7 ROUND→MATCH with row-round+remainder policy tested on all official cell pairs; UNDERIVABLE_CELLS.md proof before any owner-boundary claim; matrix redefinition headline (الف) visible current-column MR cells / (ب) all cells + per-note source column; LOG ≤300 lines) then **Q1…Q8** (real ledger note tables → official fixtures via ManualInput → comparative columns → EQ/CF → roll-forwards → related parties → remaining notes/texts → UI+print), then P7…P9. R1–R6 remain complete; booklet 3 builds the full product on top.

- **Agent operations — five-role orchestration (ADR-033, 2026-12-04):** M0 manager + A1 Analyst / B1 Backend / F1 Frontend / D1 DevOps / T1 Independent Tester; auto-discovered through the `AGENTS.md` pointer; entry point `docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md`, per-role prompts `docs/agent-orchestration/AGENT_PROMPTS.md`. Orchestration adds operating procedure only — it never overrides `AGENTS.md`, `docs/ACCEPTANCE_POLICY.md`, or the booklets; a T1 verdict is verification evidence, not acceptance. **ADR-034 (2026-12-04):** the owner delegated integration to the executing agent — merge after T1 PASS + green CI on the real head (squash, into `source-data-cleanup`); tagging/releases remain owner actions.

## Status vocabulary

| State | Meaning |
|---|---|
| VERIFIED_AND_MERGED | Present on the accepted branch with Git evidence. |
| IN_PROGRESS | Work is in an open PR and is not accepted. |
| NOT_IMPLEMENTED | Required capability is absent. |
| BLOCKED | Work cannot proceed until the recorded blocker is resolved. |

## Accepted state — booklet Phases 0–9 (all MERGED via PR #96)

All Phase 0–9 work below is **VERIFIED_AND_MERGED** on `source-data-cleanup` at head `46253c9` (squash of PR #96). Evidence is the merged head plus post-merge CI; per-commit references are the pre-squash implementation history on `arena/094f314c-aram`.

| Phase / capability | State | Evidence |
|---|---|---|
| Phase 0 debts D-01..D-07, D-10..D-12 (LedgerBalance, controls C-01..04, rial money, code/header normalization, source store, immutability+audit+reopen, hierarchy, inspection guards, CI gates) | VERIFIED_AND_MERGED | head `46253c9`; ADR-012/013/014/016/017 |
| Phase 1 statements + drill-down | VERIFIED_AND_MERGED | head `46253c9`; ADR-018 |
| Phase 2 mapping import/export | VERIFIED_AND_MERGED | head `46253c9`; ADR-019 |
| Phase 3 note formula engine (AST, no eval) | VERIFIED_AND_MERGED | head `46253c9`; ADR-020 |
| Phase 4 golden comparison (1403+1404) | VERIFIED_AND_MERGED | head `46253c9`; ADR-021 |
| Phase 5 RTL React workbench + Playwright | VERIFIED_AND_MERGED | head `46253c9`; Frontend CI #47137691857 |
| Phase 6 reviewable outputs (XLSX+JSON, exact rial + lineage) | VERIFIED_AND_MERGED | head `46253c9`; ADR-022 |
| Phase 7 users/audit/reopen/backup (roles, PBKDF2, migration 07) | VERIFIED_AND_MERGED | head `46253c9`; ADR-023 |
| Phase 8 offline desktop packaging (loopback entrypoint + PyInstaller recipe) | VERIFIED_AND_MERGED | head `46253c9`; ADR-024; no binary committed (§19) |
| Phase 9 UAT + release prep (`scripts/uat_real_data.py`) | VERIFIED_AND_MERGED | head `46253c9`; UAT evidence below |
| Review fixes: approve role gate, note/mapping edit/delete endpoints, NotesManager UI, python-multipart ADR | VERIFIED_AND_MERGED | head `46253c9`; `docs/reviews/BOOKLET_COMPLIANCE_REVIEW.md` |
| D-08 status/log refresh | VERIFIED_AND_MERGED (this B0 PR) | this entry |
| D-09 git-history rewrite | BLOCKED | owner-only; requires explicit owner directive (§19); tracked in B12 |

**Test/quality evidence at the accepted head:** backend **319 tests passed** (full local suite); Backend CI #47137691800 green (SQLite + PostgreSQL migration round-trips, ruff, mypy domain-strict + services, coverage, pip-audit); Frontend CI #47137691857 green (eslint, tsc, vitest, build, Playwright). No canonical `data/` or `samples/` file changed.

### Historical control events (reference)

Earlier accepted control events remain part of history: PR #1/#4/#6/#8/#10/#12/#13/#15/#18/#19/#20/#21 (see `docs/PROJECT_LOG.md`). Closed-unmerged candidates PR #7/#9/#16/#17 were never accepted and are reference only. The stale "V1-01 IN_PROGRESS" and "VERIFIED_BUT_UNMERGED" phase rows from prior snapshots are superseded: that work is now merged in PR #96.

## Active mission — booklet 2 course correction + C0…C10 roadmap

Booklet 2 v2.0 («اصلاح مسیر و معماری نهایی Aram», [`docs/booklet/BOOKLET_v2.0.md`](docs/booklet/BOOKLET_v2.0.md), ADR-027; appendix revised by owner 2026-12-03 — positioning + Host Integration API + accepted elements, ADR-029) **supersedes** the conflicting parts of booklet 1 and the earlier B0…B12 framing; it defines the governing roadmap **C0…C10 + optional C11** below. Positioning: Aram is an independent, pluggable financial-statement preparation/control/audit engine with a Host Integration API (REST + permissions) for future embedding; government systems (مودیان/IMED/trade), bank-invoice processing, form builder/cartable are rejected scope; messenger bots for financial data prohibited (ADR-029). One focused PR per phase task, ≤ ~1,500 changed lines excluding tests/generated data (الف‌5); PR body must match `git diff --stat` + real head (الف‌4). Executor only; independent reviewer separate; no "done" without evidence (§19). Ambiguities closed via booklet 2 §14 (default + proof + ADR, OD-01..OD-14), never by querying the owner. `data/` + `samples/` read-only with before/after tree-hash evidence per PR. No merge, no tag, no runtime network, no company-specific code (§16).

| Phase | Scope (summary) | State |
|---|---|---|
| C0 | Course correction (بخش الف): browser-edition removal (الف‌1, ADR-028); persistent core is main path (الف‌2); phase 0/1 + golden 1404 verified (الف‌3); PR honesty/size rules (الف‌4/5); `docs/PR_TRIAGE.md` (الف‌6); exit criteria (الف‌7); booklet 1+2 references | IN_PROGRESS (this PR) |
| C1 | Real vertical slice: 1404 ledger → LedgerBalance → C-01/C-02 → mapping → BS/IS → official reconciliation; golden green or diffs documented | NOT_IMPLEMENTED (core largely merged; re-verify on new model) |
| C2 | Mapping + notes (booklet 1 phases 2–3) | NOT_IMPLEMENTED |
| C3 | Four statements BS/IS/EQ/CF + all controls C-01..C-15 + two-year comparison + 1403 | NOT_IMPLEMENTED |
| C4 | Connector framework + FileConnector: plugin model, manifest, Conformance Suite, Adapter, snapshot + reconciliation | NOT_IMPLEMENTED |
| C5 | DB Connector: SQLite/PostgreSQL then SQL Server (**OD-09 revised: pyodbc-first**, python-tds fallback — ADR-029), test DB in CI, read-only source user | NOT_IMPLEMENTED |
| C6 | Data packs + generalization: template/mapping packs; "second synthetic company" CI proof (ب‌1/ب‌8); document level only after C6 (OD-12) | NOT_IMPLEMENTED |
| C7 | Full UI + outputs (booklet 1 phases 5–6 on new model): exact-rial Persian UI, PDF/XLSX; work center; print templates w/ letterhead + statutory ledgers (روزنامه/کل); Ctrl+K search; group dashboard; Host Integration API surface (ADR-029) | NOT_IMPLEMENTED |
| C8 | Security + audit (booklet 1 phase 7 + ب‌10): pilot API auth, Argon2id, DPAPI vault, encrypted backup, plugin allowlist; multi-layer access (module←company←year←row/field); source-drift detection → «نیازمند بازبینی»; dry-run; nightly document audit C-16+ (optional, post-C6) | NOT_IMPLEMENTED |
| C9 | Packaging + deployment (booklet 1 phase 8 + SBOM/signing): offline Windows, CI gates, large-file manifest; signed updates w/ auto-rollback + in-app backup/restore; Windows drift service | NOT_IMPLEMENTED |
| C10 | Acceptance: Shadow Run on a real period of two companies + owner signature | NOT_IMPLEMENTED |
| C11 | AI assistant (optional, OFF by default): understands questions only, **never generates numbers** — figures only from engine + approved CalculationRun with lineage; read-only, local/anonymized, audited (ADR-029) | NOT_IMPLEMENTED (optional) |

### C0 progress (بخش الف)

- **الف‌1 (browser removal):** DONE — `webapp/`, `docs/{app.js,index.html,bridge.py,styles.css,py,vendor}`, `scripts/build_webapp.py`, `.github/workflows/pilot-pages.yml` removed (ADR-028). Recoverable from history at `46253c9`; the named `experiment/browser-edition` branch is an owner action (Arena single-branch constraint).
- **الف‌2 (persistent core main):** VERIFIED — `domain/{controls,money,hierarchy,formula,normalization}` + `statement_api`/`admin_api` on stored `LedgerBalance` is the product path; legacy in-memory pilot (`pilot_engine/store/api/editing`, `static/pilot`) retained as logic reference, secured in C8 then retired; exception-queue persistence tracked in C4.
- **الف‌3 (phase 0/1 + golden 1404):** VERIFIED merged at `46253c9` — D-01..D-12, `test_golden.py`/`test_domain_controls.py`/`test_approval_gate.py`; real-1404 UAT evidence below.
- **الف‌4/الف‌5 (PR honesty/size):** rules added to `AGENTS.md`; this PR body matches the diff.
- **الف‌6 (PR triage):** DONE — `docs/PR_TRIAGE.md` (ADOPT #81/#89/#92; CLOSE NO-GO #82/#88; SUPERSEDED #90/#91 + #22–#80 backlog).
- **الف‌7 (exit criteria):** MET — CI green at accepted head; `PROJECT_STATUS.md` consistent with head; golden 1404 freshly re-run (`golden.compare_year`): **28 comparisons, 9 matched, 19 differences** (BS 9/16, IS 0/6, EQ 0/0, CF 0/6), **all 19 recorded one-by-one in [`docs/discrepancies.json`](docs/discrepancies.json) with cause + reproducible evidence** (16 caused: 8 presentation-sign flips with exact magnitude, note-number reuse, absent/undderived CF notes; 3 under investigation = IS notes 6/8/9, treated as bugs until proven, D1). EQ official sheet yields 0 extractable note rows (C3 parsing gap, recorded). Real-1404 approval remains blocked by C-01/C-03/C-04 (fail-loud, correct).
- **Appendix revision (owner, 2026-12-03 second message):** Databan catalog studied by owner (marketing, unverified; agent has no site access); positioning + Host Integration API recorded (ADR-029); **OD-09 revised to pyodbc-first** (python-tds fallback); accepted elements mapped to C4–C9/C11; C11 added (optional AI assistant, OFF by default, never generates numbers); rejected scope binding; booklet 2 markdown re-anchored (revision history in `MANIFEST.json`).

## Phase 9 UAT evidence (real source_1404.xlsx, read-only)

`python scripts/uat_real_data.py --year 1404` on a fresh local DB:
- Import: **131,280 raw rows** preserved (4 anomalous rows skipped + reported).
- Auto-mapping from embedded note numbers: 22 notes, 244 mappings.
- Build: BS/IS/CF/EQ persisted; 1 unmapped ordinary account surfaced.
- Golden reconciliation: core balance-sheet notes match official **rial-for-rial** (÷10⁶ half-up): 10→673,740,637 · 11→242,194 · 12-1→13,386,398 · 12-2→8,310,168 · 13→6,839,535 · 14→11,273,650 · 15→19,951,136 (plus zero notes 17-1/17-2). Remaining BS/IS differences are surfaced as discrepancies (OD-08), never silently corrected; B8 records them one-by-one in `docs/discrepancies.json`.
- Approval gate: correctly **blocks** on real-data control failures (C-01/C-03/C-04) — fail-loud, no bypass.
- Export: XLSX (6.27 MB) + JSON with **158,050 lineage rows** (file/SHA-256/sheet/row).
- Backup: created + verified (hashes + audit chain); audit chain valid.

## Booklet 2.1 — R-task progress

| Task | Scope | Status |
| --- | --- | --- |
| R1 | Real authentication (backend + frontend), backup confinement, desktop launch token, legacy surfaces | **MET** — PR #98 squash-merged 2026-12-04T09:38:06Z → `07a8ae0e` |
| R2 | Controls C-05..C-15 wired into `run_controls` + approval | **MET** — PR #100 squash-merged 2026-12-04T10:40:42Z → `a8ba20c1` |
| R3 | `build_statements` vs official; (statement, note) aggregation; IS 6/8/9 root cause; EQ/CF parsing | **PARTIAL** — PR #101 squash-merged 2026-12-04T11:50:09Z → `0578ea5c`; BS 16/16 MET, IS 6/6 source-data-blocked → owner escalation (retroactive T1 PASS) |
| R4 | Remove `create_all` from the production path; backup → `alembic upgrade head` → trigger check | **MET** — PR #117 squash-merged 2026-12-04T15:26:12Z → `bf257241`; Alembic-only init + restore flow; ADR-035; 20 tests |
| R5 | `docs/c01_exceptions.json` — the six C-01 source rows, unapprovable until resolved | **MET** — PR #118 squash-merged 2026-12-04T15:43:20Z → `f8c88773`; registry of 6 rows / 3 offsetting pairs, UNAPPROVABLE; 6 integrity tests |
| R6 | Propose marking the `v1.0.0` Release as pre-release; `experiment/browser-edition` = owner action | **MET** — PR #119 squash-merged 2026-12-04T15:50:49Z → `88fdefb7`; proposal + C10 checklist in `docs/release/RELEASE_CHECKLIST_v1.0.0.md`; marking/tagging/branch remain owner actions |

### R1 acceptance ← evidence

All R1 criteria are met; the full «معیار پذیرش ← شاهد» table is in the R1 PR report.
Witnesses: the 33 tests in `backend/tests/test_auth_r1.py`, the frontend vitest suite,
and `frontend/e2e/session.spec.ts` (CI starts uvicorn on a migrated throwaway DB with
`ARAM_E2E_BACKEND=1`). Migration `20261204_08` verified on a populated copy: 131,280
ledger rows, 2 users, 28 triggers unchanged.

Backend **354 passed** (was 319); frontend **15 vitest tests / 5 files**; ruff, mypy, tsc, eslint all clean.

### R2 acceptance ← evidence

| معیار پذیرش | شاهد |
| --- | --- |
| C-05..C-15 implemented as pure functions with Persian messages and booklet 1 §7 severities | `backend/src/aram_backend/domain/controls.py` (`check_c05`…`check_c15`); `tests/test_controls_r2.py` positive + negative case per control |
| `run_controls` always returns the full set | `TestFullSet::test_fifteen_controls_always_present`; `test_domain_controls.py::test_stable_order`; `test_preflight.py::test_all_fifteen_controls_present` |
| Approval runs every ERROR control | `services/approval.py` → `build_control_context`; `TestCompleteYearThroughApi::test_all_fifteen_run_and_approval_succeeds` |
| Missing input ⇒ «اجرا نشد: دلیل» **and** approval blocked | `TestApprovalRejectsIncompleteControls`, `TestPreflightApi::test_approval_is_rejected_when_error_controls_did_not_run`; live 1404 preflight shows 8 unrun controls and `can_approve: false` |
| **15 controls visible in preflight** | `GET /api/v1/years/1/preflight` on the live 131,280-row DB → `controls: 15` (7.2 s); `TestPreflightApi::test_preflight_returns_fifteen_controls_with_ran_flags` |
| WARN never blocks; C-13 ERROR in CI / INFO in UI | `TestC13Official`, `TestC14SuddenChange::test_large_change_warns_not_blocks`, `TestFullSet::test_failing_warn_is_not_a_blocking_severity` |

Backend **404 passed / exit 0** (was 354); frontend **17 vitest tests / 6 files**; ruff check + format, mypy (23 files), tsc, eslint, build all clean.
Decisions in **ADR-031**: unrun ≠ pass; explicit note roles (never inferred); refused approvals are audited; `POST /companies/{id}/years` so a prior year can actually be loaded.
Authored lines excl. tests/data: **968 / 1500**.

### R3 acceptance ← evidence

| معیار پذیرش | شاهد | وضعیت |
| --- | --- | --- |
| Compare **`build_statements` output** (not a separate source aggregation) | `services/statement_compare.py` reads persisted `StatementLine` rows; `TestBuiltComparison` | MET |
| Aggregate by **(statement, note)** | `TestBuiltComparison::test_note_keys_are_scoped_by_statement` | MET |
| Display-sign policy per section/note; stored values untouched | ADR-032 §1/§4; `test_statement_build.py::test_bs_is_totals_and_signs`; no stored figure is modified by the comparison | MET |
| **BS 16/16** | live run on real 1404 (131,280 rows): all 16 notes Δ=0 | **MET** |
| **IS 6/6** | live run: 1/6 exact. 6 → Δ−2, 7 → Δ+1 (official per-category rounding), 8/9 → ±1,111,554 reclassification, 20-3 → no source rows at all | **NOT MET** |
| Root-cause IS 6/8/9 with account-by-account deltas | `docs/discrepancies.json` v2 (cause + official cell + accounts per entry); ADR-032 | MET |
| Finish EQ parsing + CF classification (46268 = account code) | `TestOfficialParsing`: EQ 0 → 24 figures; `test_cf_account_code_is_not_treated_as_a_note` | MET (parsing); CF/EQ still not rendered |
| Regenerate `discrepancies.json` | `docs/discrepancies.json` regenerated from built output, 11 caused entries | MET |

**Why IS 6/6 cannot be met from this source:** official note 20-3 (tax −4,697,329) has no
corresponding row in `source_1404.xlsx`. Notes 8+9 combined match exactly (−9,057,668); only
their split differs, and the official's own adjustment column records exactly ±1,111,554.
No tolerance was invented and no figure was adjusted to force a match (booklet 2.1: MET only
when acceptance fully holds).

Three real engine defects were found and fixed by measuring against the official workbook:
`statement_balance` is debit-positive (not pre-signed), the CLOSING fallback leaked
non-statement rows (BS 6/16 → 16/16), and per-row note assignment was lost (migration
`20261204_09`). Decisions in **ADR-032**.

### R4 acceptance ← evidence

| معیار پذیرش | شاهد | وضعیت |
| --- | --- | --- |
| `create_all` removed from the production path | `desktop.py initialize_database` → `upgrade_to_head`; `test_no_create_all_in_production_source` (no `.create_all(` in `src/aram_backend/`) | MET |
| Desktop init = `alembic upgrade head` + trigger check | `services/schema.py`; `require_triggers` raises `SchemaError` on a missing trigger (`test_require_triggers_fails_when_one_is_missing`) | MET |
| Existing/legacy installs migrate on update | `test_initialize_database_migrates_legacy_full_schema`, `…_legacy_v100_era`, `…_upgrades_stamp_08_to_09`; populated copy 08→09 (131,280 rows + 28 triggers preserved) | MET |
| Backup flow → `alembic upgrade head` → trigger check | `backup.restore_backup` + `POST /backup/restore`; `test_restore_backup_migrates_and_checks_triggers`, `…_upgrades_a_stale_snapshot` | MET |
| Restore is fail-safe + confined | overwrite refusal, corruption refusal, path-escape 422, non-admin 403, anonymous 401 | MET |

`backend/tests/test_schema_r4.py` **20 passed**; desktop/auth/admin regression **55 passed**; ruff check + format, mypy (domain strict + services) clean. Decisions in **ADR-035**. No new runtime dependency; protected data untouched.

### R5 acceptance ← evidence

| معیار پذیرش | شاهد | وضعیت |
| --- | --- | --- |
| The six C-01 source rows recorded with real values | `docs/c01_exceptions.json` — source_row 121669/121670/121671/121672/157241/207127; opening=debit=credit=0, residual=−closing; cross-checked against the XLSX cells | MET |
| No invented financial value | generated from the real import + independent XLSX read; `test_source_sha256_anchors_to_committed_workbook` | MET |
| C-01 still blocks; year unapprovable until resolved | `summary.status=UNAPPROVABLE`, `control.blocks_approval=true`; `test_check_c01_flags_exactly_the_recorded_rows` | MET |
| Three offsetting pairs net to zero | `test_offsetting_pairs_net_to_zero` (±4,697,329,586,452 / ±20,909,528,168,795 / ±10,000,000,000,000 rial) | MET |

`backend/tests/test_c01_exceptions_r5.py` **6 passed**. The registry is documentation/data only — no control code, tolerance, or bypass changed; resolution is an owner accounting decision (decompose into real movements, or record an explicit approved exception). Source SHA-256 + protected-tree hashes baselined as reviewed false positives (secret gate 22 findings, 0 new).

## Post-R6 program completion (2026-12-04, owner "do everything" directive)

Under the owner's latest directive the agent performed every remaining check via
the **T1** role and self-merged (ADR-034); no owner-check handoffs remain. Accepted
head **`86fb4ee21d1d985363de16e93aa6616487a22cf0`** (`source-data-cleanup`).

| Item | Status | Evidence |
| --- | --- | --- |
| D1 frontend toolchain major upgrade (10 dev advisories → 0) | **DONE** | PR #121 → `f732962` @16:35:07Z; ADR-036; npm audit 0; CI green |
| Dependabot #102–#113 (12 PRs) | **ALL DISPOSITIONED** | #102→`940e2aa`, #103→`6a9acc7`, #104→`bba8e9d`, #106→`61b3b9e`, #107→`878d0ab`, #108→`83c38e5`; #105 via #122→`2626ca6`; #109/#110/#111/#112/#113 closed superseded by #121 |
| F1 frontend coverage 34%→98% (100 tests) | **DONE** | PR #123 → `1972cb4` @17:16:38Z; thresholds 95/85/90/95 |
| T1 C10 Shadow Run (single company) + R3/R5 determinations | **DONE** | PR #124 → `86fb4ee` @17:44:55Z; `docs/forensics/T1_C10_SHADOW_RUN_AND_DETERMINATIONS.md`; full R4 pipeline incl. restore; R3 BS 16/16 / IS 1/6 / CF 0/6 and R5 C-01 = 6 rows independently reproduced |
| `scripts/uat_real_data.py` R4 path + restore | **DONE** | PR #124; verified end-to-end (restore rev 20261204_09, triggers_ok) |
| Release-state decision | **RECORDED** | ADR-037: tagging/Release/preservation-branch remain owner actions; C10 GA needs a 2nd company + owner signature |

**R3/R5 determination:** the IS residue (notes 6/7 rounding, 8/9 ±1,111,554
reclassification) and the six C-01 rows are **source-data / owner-decision items,
not code defects**; no value, mapping, tolerance, or second company was invented.
Fiscal 1404 stays **UNAPPROVABLE** (fail-closed gate verified). **Correction
(ADR-038 / booklet 3 K-1):** the earlier "20-3 absent from source" claim is
**withdrawn** — the tax charge 4,697,329,586,452 rial exists at `source_1404.xlsx`
row 121669 (mislabeled note 13); 20-3 is a derived note. The 6/7 gap is a
display-line rounding policy and 8/9 a statement-level reclass — engine
capabilities (B1-02/03), not source defects. See `docs/analysis/IS_RESIDUE.md`.

**Remaining = owner publication/signature acts only** (prepared, not pending
verification): publish `v1.0.0` as pre-release; create `experiment/browser-edition`
@ `46253c9` (blocked for the agent by the single-branch constraint); resolve/waive
R3/R5; process a second company's real period; complete C8/C9 packaging/SBOM/signing;
**sign C10**. See ADR-037 + `docs/release/RELEASE_CHECKLIST_v1.0.0.md`.

## Booklet 3 — product build (P0…P9), ADR-038

Booklet 3 v1.0 (owner, 2026-12-03) is the governing work order: build the 4
statements + notes 1–29 + optional budget from versioned **packs**, measured by a
cell-by-cell **golden matrix** (matched ÷ numeric cells, excl. `#REF!`). Full
reproduction confirmed the current engine is a note-total mapper (CF/EQ 0 lines,
BS unbalanced without retained earnings, no note tables, no restatement layer) —
see `docs/verification/FULL_STATEMENT_VERIFICATION_FA.md`.

| Phase | Scope | Status |
| --- | --- | --- |
| P0 | A1-01…04 forensics; golden tool; B1-02 rounding; B1-03 adjustment layer → IS 6/6 + baseline matrix | **IN_PROGRESS** — A1-01…04 delivered (`docs/analysis/`), ADR-038 accepted; **golden tool delivered** (`tools/golden_extract.py` + `tools/golden_matrix.py`, `tests/golden/official_{1402,1403,1404}.json`, 16 tests); **1404 baseline 17/5357**; **B1-01 pack foundation delivered** (`packs/`, `domain/pack.py`, generality guard); **B1-02 per-display-line rounding delivered** (`rounding_unit` per note + company kol-split 6→6/7): IS 5 MATCH, **IS 6 MATCH −245,897,444** (per-row half-up), IS 7 ROUND −62,814,142 (Δ1, nature-allocation pack pending), BS 16/16 preserved; **B1-03 audited adjustment layer delivered** (`domain/adjustment.py` + hash-chained audit; 8/9 ±1,111,554 reclass + derived tax 20-3 from documented components): IS 8/9/20-3 MATCH → IS 6/6 built; **Q0-1 delivered (ADR-045): note 7 ROUND→MATCH −62,814,143** via display-line grouping (detail2 nature prefix + allocation aliases 21400XX→21XX, per-line half-up then sum) + residual-allocation policy tested on all 1250 official MR↔rial pairs (179/179 note-sheet 1404 pairs |Δ|≤1, zero anomalies); headline **22/5357 = 0.41%**, **ROUND 0, SIGN_ONLY 0, VALUE_DIFF 0**. **P0 rounding gate met** (booklet 3.1 §1.9: zero ROUND/SIGN_ONLY); CF 6 cells MISSING_ENGINE (Q4); note tables 0/5329 (Q1) |
| P1 | B1-01 pack model; B1-04 multi-period/RestatementSet; F1-01 three-column statements | **IN_PROGRESS** — **B1-01 pack foundation delivered** (pulled forward per ADR-038 §5): `packs/` + `domain/pack.py` (StatementTemplate/NoteSpec, K1–K9 + L/D/M/B/X enums, internal→printed map), synthetic `packs/demo-co/` second company, automated generality guard (`test_pack_generality.py`); **B1-04 multi-period foundation delivered** (`domain/restatement.py`: RestatementSet documented-input contract + `three_column` arithmetic, ADR-040); **B1-04 build wiring delivered** (`services/multi_period.py`: `build_multi_period` builds current+prior from their own ledgers, `note_totals_mr` half-up extraction, audited `restatement_applied`, ADR-042) + **3-column measurement** (`tools/golden_multi_period.py` → `docs/golden/MULTIPERIOD_1404.md`: current **16/16**, prior_restatement **10/16**, prior_opening **2/16**). **Q3 comparative columns delivered:** `three_column(opening=)` + PriorStatementImport + `build_multi_period(opening_import=)`; official note-22 fixtures (`restatement_1403.json`, `prior_statement_1402.json`, provenance official_workbook_fixture) → **BS current 16/16, prior_restatement 16/16 (was 10), prior_opening 16/16 (was 2)** — zero ROUND/VALUE_DIFF/MISSING_ENGINE. P1 backend gate met for BS×3; F1-01 not started |
| P2 | note engines K1–K9 (B1-05) | **IN_PROGRESS — Q1 real note tables landing** — `domain/note_table.py` (K1–K9 grid, L/D/M, safe derivation, undetermined→None, ADR-041) + **`services/note_table_build.py` (Q1, ADR-046):** groups a note's mapped accounts by «یادداشت جزء» (persisted `source_detail_note`, migration `20261205_11`), statement-balance basis × sign, half-up MR + Q0-1 residual allocation (`largest_remainder`/`largest_line`), derived subtotal/total rows, mirror + prior-year columns; layout is pack data (`tools/golden_note_layouts.json`). **Notes 13/14/15/20/22 current + 1403 prior built, all emitted cells MATCH** → note-table cells **(الف) 0→59, (ب) 0→66**; headline **(الف) 81/3485 = 2.32%, (ب) 88/5357 = 1.64%**. Remaining Q1: IS notes 5/6/7/8/9 (counterparty + nature multi-column) + roll-forward notes. **Correction (booklet 3.1 §1.8):** notes 6/7/12/13/14/15/18/21 detail rows ARE ledger-derivable via «یادداشت جزء» grouping; only genuinely absent cells (volumes, allocations, texts) are M, proven cell-by-cell in UNDERIVABLE_CELLS.md (Q0-2) |
| P5 | persistent manual inputs + two-person approval (B1-09/F1-03) | **IN_PROGRESS** — **manual-input mechanism delivered** (ADR-043): `ManualInput` + `manual_inputs` (migration `20261205_10`), maker≠checker approval, mandatory reason+evidence, versioned re-submission, hash-chained audit, `approved_inputs` reader (approved-only, undetermined≠0), locked-year trigger guard. **Q2 delivered:** `provenance` column (migration `20261205_12`); `tools/official_fixtures.py` → `tests/golden/fixtures/manual_inputs_<سال>.json` (gas volumes m³, provenance=`official_workbook_fixture`, TEST/DEMO only); two-person `load_manual_input_fixtures`; real-mode `approve_year` REJECTS fixture provenance (`assert_no_fixture_inputs`, audited refusal, year stays Draft). 12 tests; backend 654 passed cov 91%. Volume consumer wiring arrives with Q1 IS note 5 |
| P6 | print document (B1-12) | **IN_PROGRESS** — **print-document structure mechanism delivered** (`domain/print_document.py`: auto numbering per kind + explicit pack numbers, cross-reference resolution, dangling-ref blocking, duplicate detection, TOC; ADR-044). Offline RTL renderer (PDF/Word/Excel + bundled Vazirmatn) + content assembly next |
| P3…P4, P7…P9 | EQ/CF, related parties, connectors, packaging, two-company Shadow Run | NOT_IMPLEMENTED |
| Q0 (booklet 3.1) | mandatory corrections: Q0-1 rounding/note 7; Q0-2 UNDERIVABLE_CELLS proof; Q0-3 matrix redefinition; Q0-4 records | **IN_PROGRESS** — Q0-4 merged (#136, `1245f80`; LOG ≤300 lines, pre-2026-12-04 archived verbatim; matrix numbers replace «complete» claims). **Q0-1 merged (#137, `ad1e656`, ADR-045):** `domain/display_group.py` + grouped row-unit build; note 7 ROUND→MATCH (−62,814,143); matrix 1404 **21/5357→22/5357**, ROUND/SIGN_ONLY/VALUE_DIFF all 0; `tools/official_rounding_pairs.py` + fixture (1250 pairs) + 29 tests. **Q0-2 delivered (this PR):** `docs/analysis/UNDERIVABLE_CELLS.md` cell-by-cell queried proof — truly-underivable set **U empty** among disclosed cells; non-ledger M/B/X items are **official-present (O)**, owner-gated in real mode (provenance rejection); blanket owner-boundary claim retracted; `DATA_REQUIREMENTS_MATRIX.md` carries per-group query witnesses. **Q0-3 delivered (this PR, D1):** `golden_matrix.py` dual headline — **(الف) visible-MR 22/3485 = 0.63%** (raw-rial duplicate cols dropped), **(ب) all 22/5357 = 0.41%**; per-note Source column (L/D/M/X/B) + per-print-page note-table summary; `tools/golden_note_source.json` data; 6 new tests (21 total). **Q0 block complete (Q0-1/2/3/4 all merged).** Next: Q1 (real pure-ledger note tables) |
| F1 (any) | frontend three-column, manual-input forms, print UI | **NOT_IMPLEMENTED — no F1 work done (booklet 3.1 §1.6)** |

**A1 forensic corrections accepted (booklet 3 §2, evidence `docs/analysis/`):**
K-1 type-o labels unreliable (tax 20-3 present at row 121669); K-2 display-line
rounding (COGS exact at row level, SG&A needs 11 nature lines); K-3 statement-level
8/9 reclass (official IS col 11); K-4 internal→printed note map is pack data;
K-5 only 20 numeric ledger labels (notes 1–4/7/23–29 are derived/manual/budget).
Restatement (+174,783,840 M assets) is owner input, absent from every ledger.

## Known gaps feeding the C-phases (honest residual risks)

- **Authorization forgeability — CLOSED in R1 (2026-12-04, ADR-030).** Was: roles derived from a client-supplied `actor` body string; `"actor":"admin"` granted admin to anyone; most endpoints unguarded; approval open when no users existed; `pilot_api.py` exposed 17 unauthenticated routes. Now: `actor` removed from every request model; identity comes only from `current_user` resolving a 256-bit bearer token whose SHA-256 is stored server-side (8-hour absolute TTL, logout, 5-attempt lockout for 15 minutes, PBKDF2 600,000); every route except `/health`, `/auth/login`, `/auth/launch` and the one-time first-admin bootstrap requires a session, reads included; approval without users is impossible; the pilot router and the legacy `/` UI are out of the app; backup `dest` is confined to the data folder; the desktop launcher gates the local API with a one-time token. Evidence: `backend/tests/test_auth_r1.py` (33 tests). Remaining C8 scope: DPAPI vault, encrypted backup, plugin allowlist, row/field-level access layers.
- `frontend/src/lib/format.ts` uses `Number(value)` (float risk) (C7).
- ~~Only 4 of 15 controls implemented~~ — **closed by R2**: all C-01..C-15 run, an unrun ERROR blocks approval and reports «اجرا نشد: دلیل» (ADR-031).
- C-13 now has a feed (`official_comparisons` + `POST /years/{id}/official-comparison`, R3); it still reports «اجرا نشد» until an official workbook is supplied for the year.
- **Account natures are not populated** by any import path (`account_versions` is empty on real data), so C-15 reports «اجرا نشد» (WARN, non-blocking). A chart-of-accounts import is still missing.
- **CF/EQ are still not rendered** (`RENDERED_STATEMENTS=("BS","IS")`). Their official layouts are parsed (R3) but no built statement exists, so CF is 0/6 and C-07 compares their note totals against nothing → carried forward.
- **IS 8/9 need an explicit reclassification decision** (1,111,554 million rial) and **IS 20-3 has no source rows**; both are recorded with cause in `docs/discrepancies.json`.
- ~~Desktop install bypasses Alembic~~ — **CLOSED in R4 (2026-12-04, ADR-035).** `desktop.py initialize_database` now runs `alembic upgrade head` + a D-07 trigger check (no `create_all` in `src/aram_backend/`, guarded by a test); `backup.restore_backup` + `POST /backup/restore` verify → migrate → trigger-check a snapshot. Fresh, versioned, and legacy `create_all` DBs all converge to head (migration 01 is checkfirst `create_all`; 02–09 are guarded) — verified on a populated 131,280-row copy (08→09, rows + 28 triggers preserved) and simulated legacy installs. Evidence: `backend/tests/test_schema_r4.py` (20 tests).
- ImportRun/CalculationRun/LineageEdge/Adjustment/UnknownAccountQueue/carried_from_year_id/calculation_run_id refs absent; pilot exception queue not persisted in `domain/` (C1/C4).
- `note_engine.acct()` is closing-only; statement_balance-only rows evaluate 0 in notes (C1/C3).
- No connector framework / Source Adapter / snapshot reconciliation yet (C4/C5/C6). **Pack foundation + generality grep guard delivered (B1-01, ADR-038):** `packs/` (versioned StatementTemplate/NoteSpec JSON), `domain/pack.py` validator, synthetic second company `packs/demo-co/`, and `test_pack_generality.py` (no company name/account code in product source; second company builds from a pack alone). Pack→DB loader (B1-05) still pending.
- CI: prod-dependency `npm audit --omit=dev --audit-level=moderate` gate + frontend coverage gate + repo-wide pre-commit/secret-gate/Dependabot (frontend coverage + audit in Frontend CI; `Repo Hygiene` runs pre-commit + detect-secrets baseline gate on every PR). ~~Dev-only advisories in the vitest/vite chain await a major-upgrade task~~ — **CLOSED (2026-12-04, ADR-036, PR #121 → `f732962`):** coordinated vite 5→8 / vitest 2→5 / coverage-v8 5 / plugin-react 5.2 / react-hooks 7 / globals 17 / jsdom 27 upgrade; `npm audit` → **0 vulnerabilities** (all 10 dev advisories cleared); lint/typecheck/build/Playwright green. **All 12 Dependabot PRs (#102–#113) dispositioned** (7 merged incl. #105 via #122; 5 closed superseded). ~~The 80/90 frontend coverage target remains open~~ — **F1 coverage raised (PR #123 → `1972cb4`):** statements 34→**97.88**, branches 28→**87.62**, functions 27→**95.62**, lines 34→**98.58** (17→**100 tests**); thresholds raised consciously to 95/85/90/95 (`autoUpdate:false`). **services-mypy strictness remains open (C9).**
- Backup unencrypted; no DPAPI vault / plugin allowlist / SBOM yet (C8/C9).
- Browser edition removed (C0); single reference UI = React workbench. Backend `static/pilot` files remain in the tree but are no longer served or mounted (R1); the pilot router keeps the `current_user` dependency and is exercised only by a test-only app.
- Windows EXE not built; clean-machine install log + Shadow Run two-company + owner signature pending (C9/C10).
- `docs/discrepancies.json` now records all 19 golden-1404 differences with cause+evidence (الف‌7 met); 3 IS magnitude mismatches remain under investigation (bugs until proven, D1) and build-vs-official comparison is added in C3.
- **PR-discipline violation recorded (independent review):** merged PR #96 bundled all 10 phases in one PR (154 files, +24,327 lines ≈ 16× the الف‌5 cap), its body cited a stale head (`969f608` vs merged `babe829`), and it merged without independent review under a one-time owner waiver. Historical; cannot be un-merged. Booklet 2 الف‌4/الف‌5 now enforced in `AGENTS.md` for all future PRs.
- Booklet 1 markdown is a token-reversal PDF extraction (ADR-025): RTL/English-code artifacts possible; the original PDF SHA-256 is the authoritative anchor. A faithful re-extraction awaits a docx original or a better bidi method (owner option).

## Release procedure (owner)

The implementation author does **not** merge or tag (§19 / booklet 2 §16). Tag `v1.0.0` already exists on `46253c9` (owner-authorized pre-mission). After C0…C9 acceptance, prepare the release checklist here (owner tags, retained artifact, clean-machine offline install log, SBOM/signing); final acceptance is **C10**: Shadow Run on a real period of two companies + owner signature (booklet 2 §15). Do not tag. **R6 prepared the proposal + checklist: [`docs/release/RELEASE_CHECKLIST_v1.0.0.md`](docs/release/RELEASE_CHECKLIST_v1.0.0.md)** — verified live that `v1.0.0` is an annotated tag → `46253c9` with **no Release object**, and `experiment/browser-edition` is absent; marking pre-release, publishing, and the preservation branch are owner actions. **ADR-037 (2026-12-04)** records the release-state decision under the owner's "do everything" directive: the directive delegates *verification* (done via T1), not publication; tagging/Release/branch creation remain owner actions (ADR-034 not reversed; the single-branch session constraint blocks branch creation; C10 GA needs a second company + owner signature). The agent completed all verification/evidence/integration work; the owner's remaining acts are one-command publication + signature. Git-history rewrite / large-file external migration stays BLOCKED absent an explicit owner directive (C9).

## Control documents

- [Project log](docs/PROJECT_LOG.md)
- [Decision log](docs/DECISION_LOG.md)
- [Acceptance policy](docs/ACCEPTANCE_POLICY.md)
- [Booklet v1.0 (reference)](docs/booklet/BOOKLET_v1.0.md) · [Booklet v2.0 (course correction)](docs/booklet/BOOKLET_v2.0.md) · [manifest](docs/booklet/MANIFEST.json)
- [PR triage (الف‌6)](docs/PR_TRIAGE.md)
- [Discrepancy registry (skeleton)](docs/discrepancies.json)
- [Archived analytical documents](docs/archive/README.md)
- [Master recovery prompt](docs/handoff/MASTER_RECOVERY_PROMPT.md)
- [Latest handoff snapshot](docs/handoff/LATEST_HANDOFF.md)
- [Saveable ChatGPT bootstrap prompt](docs/handoff/CHATGPT_BOOTSTRAP_PROMPT.txt)

## Q8 (in progress) — UI + print

- **Q8 part 1 (this PR):** offline RTL print outputs with the bundled Vazirmatn font (D1-01).
  - `services/print_render.py`: export payload + ADR-044 `PrintDocument` → RTL Word (.docx), `w:bidi` paragraphs, Vazirmatn on ascii/hAnsi/cs, TOC + numbered sections.
  - `export_statements_word_ready`: print-template workbook (company letterhead, RTL sheets, thousands-separated million rial, bundled font on every cell).
  - Bundled assets: `assets/fonts/Vazirmatn-{Regular,Bold}.ttf` + `OFL.txt`, declared as package-data; renderer is fully offline.
  - API `format=docx|xlsx-print` + «خروجی Word» / «خروجی چاپی اکسل» buttons.
  - Evidence: `test_print_render.py` 11 tests; coverage 97% both modules; backend **775 passed cov 91%**; frontend **100 passed**, `tsc` clean, build OK; ruff + mypy domain+services Success (53 files).
- **Matrix unchanged:** (الف) **895/3485 = 25.68%**, (ب) **918/5357 = 17.14%**, statement **28/28** — presentation-only, no double-counted figure.
- **Next:** Q8 part 2 — F1-01…06 UI surface wiring (CF/EQ/movement/asset/related-party/risk/disclosure/PPE sub-note services into the product path, `RENDERED_STATEMENTS` gap) + PDF renderer; then P7–P9.

## Q8 part 2 (this PR) — analysed statements reachable from the product

- `services/analysis_view.py` + `GET /years/{id}/analysis` + `AnalysisPanel`: cash flow and
  equity roll-forward are now viewable in the product with their identity verdicts. Without
  documented owner inputs an analysis is reported **unavailable with a reason** — never a zero.
- Fixed a real domain defect: `assemble_cashflow` raised `KeyError` (now `CashflowError`) for an
  unknown section.
- Backend **788 passed cov 92%** (domain 98%); frontend **103 passed**, tsc clean, build OK.
- Matrix unchanged: (الف) 895/3485, (ب) 918/5357, statements 28/28.
- Next: Q8 part 3 — PDF renderer + remaining F1 note panels; then P7–P9.

## Q8 part 3 (this PR) — offline RTL PDF

- `render_pdf` in `services/print_render.py`: shaped Persian (arabic-reshaper + bidi),
  bundled Vazirmatn **embedded** in the PDF, TOC + numbered sections, word wrapping and
  page breaks; `format=pdf` on the export route + «خروجی PDF» button.
- Word and PDF now share one row extractor (`_section_rows`) so their content cannot drift.
- Backend **797 passed cov 92%** (domain 98%, print_render 98%); frontend **108 passed**,
  branches 88.49%. Matrix unchanged: 895/3485, 918/5357, 28/28.
- Next: remaining F1 note panels, then P7–P9.

## Q8 part 4 (this PR) — owner-gated note panels with an explicit demo window

- Six owner-gated notes (roll-forward, asset matrix, related-party, risk, disclosure, PPE sub-notes)
  are viewable in the product **only** through `demo=true`, which loads the shipped TEST/DEMO
  fixtures and labels every payload with its provenance; a non-demo provenance is refused.
- Without `demo` the API returns the honest empty state — never a fabricated note.
- Backend **809 passed cov 92%**; frontend **110 passed** branches 86.99%. Matrix unchanged.
- **Q8 complete** (UI + print: Word, print-Excel, PDF, bundled Vazirmatn, analysed statements,
  owner-gated panels). Next: **P7–P9**.

## P7–P9 (this PR) — connector, second company, packaging bundle

- **P7:** `domain/connector.py` maps an external vocabulary onto the engine and emits a validated
  pack; unmapped/undisclosed note maps block rather than defaulting to identity. Second fictional
  company shipped as `packs/demo-co-2/` (connector + emitted pack).
- **P8:** fixed a real packaging defect — the PyInstaller spec never bundled the Vazirmatn fonts, so a
  packaged app could not render PDF/Word. The recipe is now tested through PyInstaller's own hook.
- **P9:** two-company shadow run test builds both packs side by side and asserts each is internally
  consistent and fully data-described.
- Backend **834 passed cov 92%** (domain 98%). Matrix unchanged: 895/3485, 918/5357, 28/28.
- **Priority chain Q1→Q8 + P7–P9 delivered.**

## Q10 (this PR) — note tables the ledger can actually supply

- Found the real join key: the ledger's «یادداشت کل» / «یادداشت جزء» columns, not the printed
  account codes (the ledger has **no** `21xx` account at all — 396 distinct `8xxx` values).
- Fixed three measurement defects: note bleeding between 12-1/12-2 (one account feeds both notes),
  a missing `per_line` rounding policy for worksheets filled cell by cell (note 18-1), and label
  resolution across the sources' inconsistent whitespace and ambiguous «سایر» prefix.
- New pack layouts for printed notes **18-1** (sheet 24), **12-1** (20) and **12-2** (21).
- **Matrix 1404:** **(الف) 895 → 943 / 3485 = 27.06%**, **(ب) 918 → 966 / 5357 = 18.03%**;
  statement **28/28** unchanged; ROUND / SIGN_ONLY / VALUE_DIFF 0.
- Backend **841 passed** (note-table build 8 → 15 tests); ruff/format clean; secret gate 0 new.
- Remaining unmatched note cells are owner-only splits, each with a query recorded in
  `docs/analysis/NOTE_TABLE_DERIVABILITY.md` — no blanket boundary claimed.

### WIN2-03H accepted; WIN2-04A active

PR198 merged as `0a8b2a590e5a34435515c234a2a028340c4a7f26` after
exacta81c7d7 independent T1 (1057backendPASS/91.68%,136actualDBfocusedPASS,
174frontendPASS,8realAPIPlaywrightPASS), all9CI PASS and clean external review.
This supersedes earlier 03H pending-gate notes; stopped older T1 runs were NOT
acceptance. See PR198 comment7551338299 and
[active workbook work order](docs/work-orders/WIN2-04A_VERSIONED_WORKBOOK.md).
Unified workbook/full normal-user journey/final Setup upgrades from BOTH188and192
remain unfinished. Financial activation remains CLOSED.

### PH1-03b candidate — real API commit race

[Bounded work order](docs/work-orders/PH1-03B_APPROVAL_RACE.md): reproduced real
SQLite/PostgreSQL check-to-commit escape. Candidate year-row barrier+DB input
guards/migration20; dedicated11PASS1dialectskip locally; full freshT1/exactheadCI
PENDING. PH1-03b/phase1 NOT CLOSED. Independent technical defect
PH1-SOURCE-MIME-01: PostgreSQL XLSX MIME exceeds SourceFile.content_type varchar64;
needs focused metadata migration+actualXLSX regression. StrictCSV race evidence
is not XLSX acceptance. Workbook persistence changes serialized; codec independent.

### PH1-03b accepted; PH1-04 source MIME candidate

#199 merged5b31df898645c3189164eaa0c3c0a6787935a2a1 after independent
T1 verdict7557195995 and all7CI on exactbc13676. Dedicated realAPI race evidence
closes PH1-03b only (both note/ledger orders, fresh committed reads), not phase1.
Next [PH1-04](docs/work-orders/PH1-04_SOURCE_MIME.md): full65-character XLSX MIME
safely preserved via PG width128/migration21; actualSQLite/PG HTTP+populated
migration4PASS5.63s locally; full exactheadT1/CI/review PENDING. Supersedes MIME
reproduction-only note. Workbook codec and two UI fixes independently prepared,
not yet merged/exposed. Financial activation and full five-phase delivery OPEN.

### PH1-04 accepted; PH3-01 focused UI candidate

#200 merged4637eedd8483cd291f5a909bb4b78af31a11eb7d after same-head all7CI,
independent1064backendPASS/171actualDBfocusedPASS/174frontendPASS/8realAPIbrowserPASS,
verdict7557840755. Full XLSX MIME issue closed, not whole phase1.
[PH3-01](docs/work-orders/PH3-01_PERIOD_LIST_PRINT_XLSX.md): immediate new saved
period and correct print .xlsx suffix; baseline2FAIL, local32focusedPASS,
realAPI print workbook reopen PASS; final exactheadT1/CI/review PENDING.
Workbook codec33localPASS prepared separately; no atomic importer exposed yet.
Real-year matrix recheck unchanged, fixture vs derived separated; final Windows,
restore, four-statement operational/financial evidence gates remain OPEN.

### PH3-01 accepted; WIN2-04A codec candidate

#201 merged8b73e581aabc5138d84ced09f6b0daab0e0d78d2 after independent181frontend
and8realAPIbrowserPASS, all6exact-headCI PASS, verdict7558059471. Both requested
UI defects closed; no Windows Excel visual or fullphase3 claim.
WIN2-04A codec-only candidate39localPASS/92%modulecoverage/46servicesmypyPASS,
6sheet exact-text schema+Persian coordinates and archive/XML defenses. No API
importer or DB writes exposed. Typed atomic multi-sheet planner/source+receipt,
actualSQLite/PG stale/race/retry/late-failure proof remain OPEN; full exacthead
T1/CI/review pending. Phase1 remaining import/control/provenance gates and
financial-byte/restore/four-form/Setup188AND192 gates remain OPEN.

### WIN2-04A codec202 accepted; semantic ledger slice underway

202 squashf47aabacbb59fb6bd236338d9bba2bdb43eaae10/verdict7560182930,
independent1107backendPASS57skip92%/domain97%;214focusedPASS5skip actualDB,
181frontendPASS/8realAPIbrowserPASS7.6s; all7sameSHA CI and clean reviewPASS.
Excel text truncation review fixed before acceptance. Codec-only, no importer.
Next04B pure semantic ledger adapter23localPASS100%modulecoverage, combinedcodec
66PASS/47servicesmypyPASS. Missing required money is not zero; canonical full key
is NOT subsidiary; keep never creates a replacement. T1/CI/review pending for
this candidate. No DB writes/routes. Financial activation and all remaining
phase/importer/restore/Windows188AND192/every-delivery gates remain OPEN.

### WIN2-04B203 accepted; WIN2-04C graph semantics candidate

203 squash383fdc4c13360fc17fc5c6128ee7b697b1fda348/verdict7582488603,
T11130backendPASS57skip92%/domain97%,237focusedPASS5skip actualDB regressions,
181frontendPASS/8realAPIbrowser8.5s; all7sameSHA CI/reviewPASS. Ledger-only.
04C now proposes full typed note/row/mapping graph without DB writes;56localPASS
96%modulecoverage/122combinedPASS/48servicesmypyPASS. ExactheadT1/CI/review
pending. Whole workbook atomic apply/replay/source-store recovery and actualDB
races remain immediate next, not satisfied by pure validation. Financial
activation/fullphase/Windows final188AND192+everydelivery gates remain OPEN.

PR204 correction: owner findings reproduced19FAIL17PASS before fixing; baseline
9bb3f71 NOT ACCEPTED.92semantic development tests PASS97%coverage now cover
actual acct fields/whole-note cycles/base-delete+final-root context/signedBIGINT
money bounds and physical diagnostics. Revisedhead independentT1/CI/review
pending. No persistence/importer or financial activation accepted.

### WIN2-04C204 corrected acceptance; atomic04D started

204 squash59b28e33a9b1af583026b3134c5858049ba39f92/verdict7584208096:
four review cases first reproduced19FAIL17PASS, then fixed92semanticPASS;
independent1222backendPASS57skip/329focusedPASS5skip actualDB/181frontendPASS/
8realAPIbrowser12.2s/all7correctedSHA CI+cleanreviewPASS. Pure semantics only.
04D authoritative snapshot adapter4actualSQLitePGPASS8.37s/modulemypyPASS;
confirmation writer/endpoint NOT implemented. Next same-transaction locked
replan/full retained payload/source+head+receipt, latefailure/race/retry proofs.
Draft new service/test/order and these records are uncommitted next-slice work,
not part of204. Financial activation/fullphase/finalSetup remain OPEN.

### WIN2-04D atomic retained draft workbook candidate

At base59b28e33a9b1af583026b3134c5858049ba39f92, one transaction now covers
locked server replan/stable UUIDs/whole-file provenance/full draft payload/head/
immutable replay receipt.48localactualSQLitePGPASS56.08s/services49mypyPASS:
both source race orders, concurrent import stale/replay, late receipt failure
all-table rollback+retry, retained history/explicit evaluation/second import.
Raw replacement ledger is retained in DRAFT REVISION, NOT legacy LedgerBalance;
default financial build/runtime unchanged. No API/UI confirmation exposed.
Unreachable shared-hash blob after rollback is recovery residue, not successful
import. Exacthead independentT1/CI/review pending; phase/financial/source restore/
finalSetup gates remain OPEN.

### WIN2-04D205 accepted; shared HTTP/IO04E next

205 squash8e43eb0c0f36a4e9be89f6d547dc41bd6a98d45e/verdict7585707104:
independent1246backendPASS81skip92%/domain97%,377focusedPASS5skipactualDB,
181frontendPASS/8realAPIbrowser8.1s/all7sameSHA CI+cleanreviewPASS. Retained
DRAFT transaction only; no default financial/legacy LedgerBalance activation.
04E read-only preview+selected-file hash guard groundwork4actualSQLitePGPASS
5.34s/modulemypyPASS. Uncommitted next service/test/order, NOT newPR acceptance.
Next actual authenticated HTTP/download exports then shared UI; preview file hash
must bind confirmation bytes and service must replan locked. No new customer
Setup/tag/release. Source-byte restore/financial/final188AND192/all delivery gates OPEN.

### WIN2-04E shared workbook HTTP candidate

Base8e43eb0c0f36a4e9be89f6d547dc41bd6a98d45e: authenticated scoped download,
read-only structured preview and selected-byte-hash confirm routes now prepared.
Blank/current-structure keep; explicit raw-ledger replace; synthetic only in
empty captured period.74localactualSQLitePG IO+HTTP+atomicPASS96.31s/50services
mypyPASS, incl basename lineage baseline failure then correction, role/expired/
size/stale/hash/late failure/retry/reopen/current child+raw ledger roundtrip.
Full exacthead independentT1/CI/review pending. New workbook UI/browser workflow
NOT implemented/accepted; no default financial/source restore/finalSetup claim.

### WIN2-04E owner review correction — acceptance still pending

206 olddf6d67a not accepted. Two owner regressions reproduced2SQLiteFAIL2PGskip:
direct confirm without server preview; missing explicit before/after effects.
Revised successful preview issues persistent server-HMAC preview_id scoped to
actor/company/year/exact file (including base revision), required on confirm;
keeps205 locked replan/replay after head advances. Explicit identity before/after
notes/rows/mappings include deletions/moves/retargets.84localSQLitePG HTTP+IO+
atomicPASS107.37s/services50mypyPASS. Old independent stopped without verdict;
fresh revisedhead T1/CI/review required. UI remains separate, uncommitted, not
accepted; lost committed response+reload/reselection stable-key test mandatory.
