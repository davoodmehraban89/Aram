# ADR-053 — Approval/input commit serialization

Status: PROPOSED; PH1-03b candidate, not phase acceptance.
Base:0a8b2a590e5a34435515c234a2a028340c4a7f26 (#198).

#184 correctly compares retained build attestations but its check-to-status
window permits a concurrent input to commit after the comparison. Real HTTP
note edits reproduce this on SQLite and PostgreSQL when approval is paused
immediately after its real freshness check, before status flush. A lock held
only after status flush does not cover that window.

Decision: approval first issues UPDATE fiscal_years SET id=id for its year,
without ORM autoflush, then refreshes the year and evaluates all existing
controls/fixture/freshness gates. The caller owns the transaction and retains
the lock until success/refusal commit or rollback. No financial values, year
identity, status or timestamps are changed by this barrier statement.

SQLite reserves its single writer; year-owned input triggers check both OLD
and NEW owners for Approved/Locked. PostgreSQL input triggers update the same
year row before writing, with deterministic old/new owner ordering, then read
its persisted status. The physical row version makes a stale REPEATABLE READ
transaction fail serialization instead of approving stale inputs. No retry is
auto-approved. Migration20 installs these additive triggers; trigger presence
is part of the existing restore/startup checks. Protected-year downgrade is
refused; restore a verified compatible backup instead of weakening protection.

Database guards cover the existing year-owned source/control/statement table
inventory, including indirect note-row/statement-line owners. They do not
replace the opt-in #197 source seal, external source-byte attestation, exclusive
restore or future versioned financial build/status adapters. Database owners
with DDL privileges can remove guards and remain trusted as in prior ADRs.

Narrow DB/ORM protected-period errors become HTTP409. Unrelated database errors
are not hidden. Existing guarded editor routes retain compatible HTTP409 detail.
Input-first commits invalidate #184 attestation: HTTP422, durable stable reason
build_inputs_changed/versions, Draft unchanged. Approval-first commits reject
later input writes, preserving Approved and all prior source/build history.

Tradeoff: PostgreSQL raw bulk imports update one year row per input row; writes
within one year intentionally serialize. Measure representative large-ledger
cost in phase4. Possible deadlocks/serialization errors fail the transaction;
no claim of automatic retry or across-company performance acceptance is made.
The actual-API race uses independent request sessions/connections and real
controls, not mocked approval outcomes. Test hooks only hold a real precommit
flush or wrap the real freshness result to expose the critical window.
