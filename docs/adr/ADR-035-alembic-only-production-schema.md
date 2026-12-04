# ADR-035 — Alembic-only production schema path; backup restore migrates + checks triggers (R4)

- Status: accepted
- Date: 2026-12-04
- Scope: backend production schema initialization and the backup-restore flow.
- Implements: booklet 2.1 **R4** — «remove `create_all` from the production path;
  backup flow → `alembic upgrade head` → trigger check».
- Supersedes: the Phase-8 desktop practice of calling `Base.metadata.create_all`
  at startup (`desktop.py initialize_database`). The model metadata is still the
  single schema definition; only the *production application path* changes.

## Context

`desktop.py initialize_database` created the schema with
`Base.metadata.create_all(engine)`. `create_all` only creates **missing tables**;
it never alters an existing one. An install made at v1.0.0 therefore never
received migration `20261204_08` (auth sessions / lockout) or `20261204_09`
(`LedgerBalance.source_note`) when the application updated — the database was
silently left on a stale schema while the ORM expected the new columns. This was
reproduced live: the preview database (stamped `20261204_08`, 131,280 ledger rows)
raised `no such column: ledger_balances.source_note` under the R3 ORM.

The backup flow could create and verify a snapshot but had no restore path, so a
restored database was never migrated or trigger-checked before use.

## Decision

1. **Alembic is the only production schema path.** `initialize_database` now runs
   `alembic upgrade head` against the local database, then re-installs and
   **verifies** the D-07 trigger set (`require_triggers`); a missing trigger is a
   hard `SchemaError`. No `create_all` call remains in `src/aram_backend/`
   (enforced by `test_no_create_all_in_production_source`).
2. **A new `services/schema.py`** owns `upgrade_to_head`, `current_revision`,
   `alembic_config`, `migrations_dir` (repo checkout or PyInstaller `_MEIPASS`),
   and the trigger check. The target URL is passed via
   `config.attributes["database_url"]`; `migrations/env.py` prefers it over the
   ambient settings URL, so no process-environment mutation is needed and the CI
   path (`ARAM_DATABASE_URL` set, no attribute) is unchanged.
3. **Restore = verify → migrate → trigger check.** `backup.restore_backup`
   verifies the snapshot (hashes + audit chain), copies it into a fresh target,
   runs `alembic upgrade head`, re-installs and verifies triggers, and only then
   reports ready (`schema_revision`, `triggers_ok`). It refuses to clobber an
   existing database or non-empty store. `POST /api/v1/backup/restore` (admin
   only) restores into a confined `target` subdirectory of the data root — never
   over the live install.
4. **`db_triggers.expected_trigger_names()` / `installed_trigger_names()`** expose
   the full 28-trigger D-07 set (identical names on SQLite and PostgreSQL) so the
   check is dialect-aware and exact.

## Why `alembic upgrade head` is safe on every existing database

Migration `20260820_01` is itself `Base.metadata.create_all(bind)` (checkfirst),
and **every** later migration (02–09) is guarded — it inspects table/column/
constraint existence before acting. Consequently `upgrade head` converges:

- a **fresh** database (01 creates the schema, 02–09 are guarded no-ops);
- an **already-versioned** database (only the missing revisions run);
- a **legacy `create_all` install with no `alembic_version`** (01's checkfirst
  create_all skips existing tables; 02–09 add exactly what is missing).

No stamping ladder or schema archaeology is required. Verified empirically before
implementation (ADR evidence, reproducible):

| Case | Before | After `upgrade head` |
| --- | --- | --- |
| Populated copy, stamped 08 | 131,280 rows, 28 triggers, no `source_note` | rev 09, **131,280 rows preserved**, 28 triggers, `source_note` added |
| Legacy full-schema `create_all`, no version | rev None, all objects | rev 09, 28 triggers |
| Legacy v1.0.0-era (no `auth_sessions`/`source_note`/`password_rounds`) | rev None, objects absent | rev 09, all re-added, 28 triggers |

## Consequences

- Existing desktop installs migrate forward on update; the stale-schema defect
  (booklet 2.1 R4, was C9) is closed.
- `tests/test_schema_r4.py` (22 tests) covers fresh/idempotent/legacy/versioned
  init, the trigger check (positive + negative), restore (roundtrip, overwrite
  refusal, corruption refusal, stale-snapshot upgrade), the restore API (admin
  roundtrip, path-escape 422, non-admin 403, anonymous 401), and the
  no-`create_all`-in-production guard.
- Test fixtures and migration 01 still use `create_all` — that is correct: the
  guard scopes only `src/aram_backend/`, and migration 01 *is* the Alembic path.
- No new runtime dependency (Alembic is already required for migrations). Offline
  runtime preserved; protected `data/`/`samples/` untouched; no financial value
  changed. Tagging/releases remain owner actions (ADR-034).
