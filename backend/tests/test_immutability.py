"""D-07 acceptance: locked-year immutability via DB triggers, reopen, audit chain.

The key guarantee (booklet D3, P-08): a LOCKED year is immutable even through raw
SQL, bypassing the ORM. These tests issue raw statements to prove the database
itself enforces the rule.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from aram_backend.models import (
    Company,
    FiscalYear,
    FiscalYearStatus,
    ReopenRequest,
)
from aram_backend.services.audit import append_entry, verify_chain


def _locked_year(session):
    company = Company(code="IMM", name="شرکت")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    year.status = FiscalYearStatus.APPROVED
    session.commit()
    year.status = FiscalYearStatus.LOCKED
    session.commit()
    return year


def _draft_year(session):
    company = Company(code="IMM", name="شرکت")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.commit()
    return year


def _lock(session, year):
    year.status = FiscalYearStatus.APPROVED
    session.commit()
    year.status = FiscalYearStatus.LOCKED
    session.commit()


def _seed_balance(session, year):
    session.execute(
        text(
            "INSERT INTO source_documents (year_id, filename, file_hash, document_type, uploaded_at, created_at, updated_at) "
            "VALUES (:y, 'l.xlsx', 'h1', 'general_ledger', '2026-01-01', '2026-01-01', '2026-01-01')"
        ),
        {"y": year.id},
    )
    sd_id = session.execute(
        text("SELECT id FROM source_documents WHERE year_id=:y"), {"y": year.id}
    ).scalar()
    session.execute(
        text(
            "INSERT INTO ledger_balances (year_id, source_document_id, source_sheet, source_row, import_version, "
            "account_full_code, general_code, subsidiary_code, detail1_code, detail2_code, detail3_code, detail4_code, "
            "account_name, opening, debit, credit, closing, entry_type, created_at, updated_at) "
            "VALUES (:y, :sd, 'Source', 3, 1, '148348', '14', '8348', '', '', '', '', "
            "'نمونه', 0, 100, 0, 100, 'O', '2026-01-01', '2026-01-01')"
        ),
        {"y": year.id, "sd": sd_id},
    )
    session.commit()


class TestRawSqlImmutability:
    def test_locked_year_blocks_raw_insert(self, session):
        year = _locked_year(session)
        with pytest.raises(IntegrityError, match="locked"):
            session.execute(
                text(
                    "INSERT INTO ledger_balances (year_id, source_document_id, source_sheet, source_row, "
                    "import_version, account_full_code, account_name, opening, debit, credit, closing, created_at, updated_at) "
                    "VALUES (:y, 1, 'Source', 4, 1, '148349', 'x', 0, 0, 0, 0, '2026-01-01', '2026-01-01')"
                ),
                {"y": year.id},
            )
        session.rollback()

    def test_locked_year_blocks_raw_update(self, session):
        year = _draft_year(session)
        _seed_balance(session, year)
        _lock(session, year)
        with pytest.raises(IntegrityError, match="locked"):
            session.execute(
                text("UPDATE ledger_balances SET debit = 999 WHERE year_id = :y"),
                {"y": year.id},
            )
        session.rollback()
        # Value unchanged.
        assert (
            session.execute(
                text("SELECT debit FROM ledger_balances WHERE year_id=:y"), {"y": year.id}
            ).scalar()
            == 100
        )

    def test_locked_year_blocks_raw_delete(self, session):
        year = _draft_year(session)
        _seed_balance(session, year)
        _lock(session, year)
        with pytest.raises(IntegrityError, match="locked"):
            session.execute(text("DELETE FROM ledger_balances WHERE year_id = :y"), {"y": year.id})
        session.rollback()
        assert (
            session.execute(
                text("SELECT COUNT(*) FROM ledger_balances WHERE year_id=:y"), {"y": year.id}
            ).scalar()
            == 1
        )

    def test_draft_year_allows_writes(self, session):
        company = Company(code="DFT", name="x")
        session.add(company)
        session.flush()
        year = FiscalYear(company_id=company.id, year=1404)
        session.add(year)
        session.commit()
        session.execute(
            text(
                "INSERT INTO source_documents (year_id, filename, file_hash, document_type, uploaded_at, created_at, updated_at) "
                "VALUES (:y, 'l.xlsx', 'h2', 'general_ledger', '2026-01-01', '2026-01-01', '2026-01-01')"
            ),
            {"y": year.id},
        )
        session.commit()  # must not raise


class TestReopen:
    def test_reopen_without_request_blocked(self, session):
        year = _locked_year(session)
        year.status = FiscalYearStatus.APPROVED
        with pytest.raises(ValueError, match="ReopenRequest"):
            session.commit()
        session.rollback()

    def test_reopen_with_approved_request_allowed(self, session):
        year = _locked_year(session)
        req = ReopenRequest(year_id=year.id, reason="اصلاح", status="approved", approved_by="owner")
        session.add(req)
        session.commit()
        year.status = FiscalYearStatus.APPROVED
        session.commit()
        assert year.status == FiscalYearStatus.APPROVED

    def test_reopen_via_raw_sql_requires_request(self, session):
        year = _locked_year(session)
        with pytest.raises(IntegrityError, match="transition"):
            session.execute(
                text("UPDATE fiscal_years SET status='APPROVED' WHERE id=:y"), {"y": year.id}
            )
        session.rollback()


class TestAuditChain:
    def test_chain_builds_and_verifies(self, session):
        append_entry(session, action="import", actor="u", payload={"rows": 10})
        append_entry(session, action="approve", actor="u", payload={})
        session.commit()
        assert verify_chain(session) is True

    def test_tamper_detected(self, session):
        append_entry(session, action="import", actor="u", payload={"rows": 10})
        append_entry(session, action="approve", actor="u", payload={})
        session.commit()
        # Simulate an attacker with DB access who disables the append-only trigger
        # and corrupts a past payload hash. verify_chain must still detect it —
        # an independent tamper-evidence layer beyond the trigger.
        session.execute(text("DROP TRIGGER aram_audit_update"))
        session.execute(text("UPDATE audit_entries SET payload_hash='deadbeef' WHERE id=1"))
        session.commit()
        assert verify_chain(session) is False

    def test_audit_append_only_via_raw_sql(self, session):
        append_entry(session, action="import", actor="u", payload={})
        session.commit()
        with pytest.raises(IntegrityError, match="append-only"):
            session.execute(text("UPDATE audit_entries SET actor='hacker' WHERE id=1"))
        session.rollback()
        with pytest.raises(IntegrityError, match="append-only"):
            session.execute(text("DELETE FROM audit_entries WHERE id=1"))
        session.rollback()
