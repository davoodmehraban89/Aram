# ADR-023 — Users, controlled reopen/lock, and backup (Phase 7)

- Status: Accepted (Phase 7)
- Date: 2026-12-03
- Booklet: §15 Phase 7, §7 (year lifecycle), §12 (audit), D-07 (immutability)

## Context

The system of record already enforces year immutability (DB triggers + ORM guard),
a hash-chained append-only audit log, and a controlled reopen mechanism
(`ReopenRequest`). Phase 7 adds attributable identity, role-gated administration,
a reopen/lock workflow service + API, and provably-intact local backups — all
offline, with no runtime network and no new dependency.

## Decision

### Users and roles (`services/users.py`, `User` model)

- Local users with roles `admin` / `reviewer` / `preparer`.
- Passwords stored only as PBKDF2-HMAC-SHA256 (200k rounds) with a per-user random
  16-byte salt (stdlib `hashlib`/`secrets`); constant-time comparison
  (`hmac.compare_digest`). No plaintext, no external IdP, no network.
- `require_role` is the single authorization gate for sensitive actions.
- Bootstrap: the first user is created without an existing admin and is forced to
  `admin` (desktop install); afterwards only an admin manages users.
- Every user mutation appends a hash-chained audit entry.

### Reopen / lock (`services/reopen.py`)

- `request_reopen` (Locked year, reason required) → pending `ReopenRequest`.
- `approve_reopen` (pending → approved).
- `reopen_year` transitions LOCKED → APPROVED **only** with an approved request;
  the ORM guard and DB trigger re-check this, so there is no bypass. Reopening
  never edits locked rows in place; a later build versions the output.
- `lock_year` transitions APPROVED → LOCKED. Each step is audited.

### Backup (`services/backup.py`)

- Consistent SQLite snapshot via the sqlite3 online backup API (safe with
  concurrent writers), a copy of the content-addressed source store, and a
  `manifest.json` recording the SHA-256 of the database and every source file plus
  the audit-chain verification result.
- `verify_backup` recomputes every hash and re-checks the audit chain inside the
  snapshot; a corrupt/tampered backup is rejected. Creation refuses a non-empty
  destination and refuses to proceed if the live audit chain is broken.
- SQLite-only for the offline desktop; PostgreSQL deployments use native pg_dump.

### API (`admin_api.py`, `/api/v1`)

`POST /users` (bootstrap/admin), `GET /users`, `POST /auth/login`,
`POST /users/{username}/role|active`, `GET /audit`, `GET /audit/verify`,
`POST /years/{id}/reopen/request`, `POST /reopen/{id}/approve`,
`POST /years/{id}/reopen`, `POST /years/{id}/lock`,
`GET /years/{id}/reopen/requests`, `POST /backup`, `POST /backup/verify`.
Sensitive endpoints are role-gated (admin for users/backup; reviewer/admin for
reopen/lock) and return 403 on insufficient role.

## Consequences

- Actions are attributable to a username and provably ordered (audit chain).
- Locked years remain immutable; reopening is controlled, reasoned, and audited.
- Backups are independently verifiable before restore (hashes + audit chain).
- No new dependency; all crypto is stdlib. No runtime network.

## Rejected alternatives

- External OAuth/IdP or session tokens over the network: violates the offline,
  zero-network constraint; local role-gated identity is sufficient for a desktop.
- Storing passwords reversibly or with fast hashes: insecure; PBKDF2 + salt only.
- File-copy backup without the online API: risks a torn snapshot under writers.
- Allowing reopen without an approved request: would defeat D-07 immutability.
