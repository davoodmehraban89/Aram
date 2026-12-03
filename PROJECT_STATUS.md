# Aram Project Status

> Canonical status entry point. Update this file in every meaningful pull request. Always fetch the live accepted-branch head before acting; a committed snapshot is not a substitute for GitHub remote evidence.

## Repository baseline

- Repository: [davoodmehraban89/Aram](https://github.com/davoodmehraban89/Aram)
- Accepted branch: `source-data-cleanup`
- **Live accepted head: `46253c94405abd065dfc5e8cf080b295cb83cde4`** — squash merge of [PR #96](https://github.com/davoodmehraban89/Aram/pull/96), merged 2026-12-03T15:22:02Z (owner final acceptance).
- **Release tag `v1.0.0`** points to `46253c94405abd065dfc5e8cf080b295cb83cde4` (owner-authorized, created pre-mission). The implementation author does not tag (§19); no further tagging without owner directive.
- Post-merge CI on the accepted head: [Backend CI #47137691800](https://github.com/davoodmehraban89/Aram/actions/runs/47137691800) ✅ and [Frontend CI #47137691857](https://github.com/davoodmehraban89/Aram/actions/runs/47137691857) ✅.
- Product objective: a controlled, auditable accounting and financial-statement workflow that preserves canonical source data.
- Authoritative work order: «کتابچهٔ اجرایی تکمیل Aram» v1.0 — version-controlled at [`docs/booklet/BOOKLET_v1.0.md`](docs/booklet/BOOKLET_v1.0.md), integrity anchored by SHA-256 in [`docs/booklet/MANIFEST.json`](docs/booklet/MANIFEST.json) (ADR-025).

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

## Active mission — booklet-compliance remediation B0…B12

One focused PR per category, strictly sequential (next only after prior acceptance). Executor only; independent reviewer separate; no "done" without evidence (§19). Ambiguities closed via §17 (default + proof + ADR), never by querying the owner. `data/` + `samples/` read-only with before/after tree-hash evidence per PR.

| Category | Scope (summary) | State |
|---|---|---|
| B0 | Booklet version-controlled + manifest; status/log refresh; root analytical docs → `docs/archive/`; AGENTS.md ↔ §0.5 alignment (ADR-026); `docs/discrepancies.json` skeleton | IN_PROGRESS (this PR) |
| B1 | Security fail-closed: pilot API auth+role+audit; login lockout; PBKDF2→Argon2id; no amounts/account names in logs | NOT_IMPLEMENTED |
| B2 | Money/Persian UI: exact-rial formatting, bundled Vazirmatn, negatives/digits/dir, dark/light, Jalali in domain | NOT_IMPLEMENTED |
| B3 | Controls C-05..C-15 wired into run_controls + approval gate; ERROR year unapprovable | NOT_IMPLEMENTED |
| B4 | Data model: ImportRun/CalculationRun/LineageEdge/Adjustment/UnknownAccountQueue/carried_from_year_id/calculation_run_id; migration round-trip | NOT_IMPLEMENTED |
| B5 | Import hardening: formula-cache error, idempotency, perf, destructive tests | NOT_IMPLEMENTED |
| B6 | Mapping studio: suggestions, bulk preview, split validation, Excel diff, carry-forward | NOT_IMPLEMENTED |
| B7 | Outputs: reportlab PDF (Vazirmatn, watermark), XLSX controls sheet, real-number cells, official-from-approved-run | NOT_IMPLEMENTED |
| B8 | Golden 1403 + registry; C-05 automatic; every official difference recorded in `docs/discrepancies.json` | NOT_IMPLEMENTED |
| B9 | CI gates: npm audit, coverage 80/90, mypy --strict services, ruff format, windows build+smoke, OpenAPI contract | NOT_IMPLEMENTED |
| B10 | Encrypted backup (AES-GCM + Argon2 KDF); CI full-restore test | NOT_IMPLEMENTED |
| B11 | Drift/target layout: Pyodide layer out of scope, pilot-pages workflow, single reference UI, api/ + packaging/windows/ | NOT_IMPLEMENTED |
| B12 | Large files: `docs/data_manifest.json` SHA-256 + LFS/external plan; history rewrite BLOCKED absent owner directive | NOT_IMPLEMENTED |

## Phase 9 UAT evidence (real source_1404.xlsx, read-only)

`python scripts/uat_real_data.py --year 1404` on a fresh local DB:
- Import: **131,280 raw rows** preserved (4 anomalous rows skipped + reported).
- Auto-mapping from embedded note numbers: 22 notes, 244 mappings.
- Build: BS/IS/CF/EQ persisted; 1 unmapped ordinary account surfaced.
- Golden reconciliation: core balance-sheet notes match official **rial-for-rial** (÷10⁶ half-up): 10→673,740,637 · 11→242,194 · 12-1→13,386,398 · 12-2→8,310,168 · 13→6,839,535 · 14→11,273,650 · 15→19,951,136 (plus zero notes 17-1/17-2). Remaining BS/IS differences are surfaced as discrepancies (OD-08), never silently corrected; B8 records them one-by-one in `docs/discrepancies.json`.
- Approval gate: correctly **blocks** on real-data control failures (C-01/C-03/C-04) — fail-loud, no bypass.
- Export: XLSX (6.27 MB) + JSON with **158,050 lineage rows** (file/SHA-256/sheet/row).
- Backup: created + verified (hashes + audit chain); audit chain valid.

## Known gaps feeding the B-categories (honest residual risks)

- `pilot_api.py` exposes 17 unauthenticated routes (B1).
- `frontend/src/lib/format.ts` uses `Number(value)` (float risk) (B2).
- Only controls C-01..C-04 implemented; C-05..C-15 absent (B3).
- ImportRun/CalculationRun/LineageEdge/Adjustment/UnknownAccountQueue/carried_from_year_id/calculation_run_id refs absent (B4).
- `note_engine.acct()` is closing-only; statement_balance-only rows evaluate 0 in notes (B4/B8).
- CI: `npm ci --no-audit`, coverage gate not 80/90, services mypy non-strict (B9).
- Backup unencrypted (B10).
- Pyodide drift (`docs/py` vs `backend/src`), 3 parallel UIs, vendored wheels (B11).
- Windows EXE not built; clean-machine install log + §14 UAT signature pending (Phase 9 release checklist, owner).

## Release procedure (owner)

The implementation author does **not** merge or tag (§19). Tag `v1.0.0` already exists on `46253c9` (owner-authorized pre-mission). After B0…B11 acceptance, prepare the Phase 9 release checklist here (owner tags, retained artifact, clean-machine install log, §14 UAT signature); do not tag. B12 history rewrite stays BLOCKED absent an explicit owner directive.

## Control documents

- [Project log](docs/PROJECT_LOG.md)
- [Decision log](docs/DECISION_LOG.md)
- [Acceptance policy](docs/ACCEPTANCE_POLICY.md)
- [Booklet v1.0 (reference)](docs/booklet/BOOKLET_v1.0.md) · [manifest](docs/booklet/MANIFEST.json)
- [Discrepancy registry (skeleton)](docs/discrepancies.json)
- [Archived analytical documents](docs/archive/README.md)
- [Master recovery prompt](docs/handoff/MASTER_RECOVERY_PROMPT.md)
- [Latest handoff snapshot](docs/handoff/LATEST_HANDOFF.md)
- [Saveable ChatGPT bootstrap prompt](docs/handoff/CHATGPT_BOOTSTRAP_PROMPT.txt)
