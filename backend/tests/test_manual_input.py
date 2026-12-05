"""Documented manual inputs with two-person approval (B1-09/F1-03; ADR-043).

Maker creates a pending input citing reason + evidence; a different checker
approves it. The maker can never approve their own input. Only approved inputs
are consumed by the engines; pending/rejected/absent are undetermined, never 0.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from aram_backend.models import AuditEntry, Company, FiscalYear, ManualInput
from aram_backend.services.audit import verify_chain
from aram_backend.services.manual_input import (
    ManualInputError,
    approve_manual_input,
    approved_inputs,
    create_manual_input,
    reject_manual_input,
)


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    return year


def _create(session, year, key="tax.paid", value_mr=149_426, created_by="maker"):
    return create_manual_input(
        session,
        year.id,
        key=key,
        value_mr=value_mr,
        reason="tax paid per official tax note",
        evidence="financial_1404.xlsx note20 sheet '28' paid 149,426",
        created_by=created_by,
    )


class TestCreate:
    def test_creates_pending(self, session):
        year = _year(session)
        record = _create(session, year)
        session.commit()
        assert record.status == "pending"
        assert record.value_mr == 149_426
        assert record.version == 1
        assert record.created_by == "maker"

    def test_reason_required(self, session):
        year = _year(session)
        with pytest.raises(ManualInputError, match="reason"):
            create_manual_input(
                session, year.id, key="k", value_mr=1, reason="", evidence="e", created_by="m"
            )

    def test_evidence_required(self, session):
        year = _year(session)
        with pytest.raises(ManualInputError, match="evidence"):
            create_manual_input(
                session, year.id, key="k", value_mr=1, reason="r", evidence="", created_by="m"
            )

    def test_exactly_one_value_required(self, session):
        year = _year(session)
        with pytest.raises(ManualInputError, match="exactly one"):
            create_manual_input(session, year.id, key="k", reason="r", evidence="e", created_by="m")
        with pytest.raises(ManualInputError, match="exactly one"):
            create_manual_input(
                session,
                year.id,
                key="k",
                value_mr=1,
                value_text="t",
                reason="r",
                evidence="e",
                created_by="m",
            )

    def test_bool_value_rejected(self, session):
        year = _year(session)
        with pytest.raises(ManualInputError, match="integer"):
            create_manual_input(
                session, year.id, key="k", value_mr=True, reason="r", evidence="e", created_by="m"
            )

    def test_text_narrative(self, session):
        year = _year(session)
        record = create_manual_input(
            session,
            year.id,
            key="note1.narrative",
            value_text="فعالیت اصلی شرکت انتقال گاز",
            reason="company activity narrative",
            evidence="official note 1",
            created_by="maker",
        )
        session.commit()
        assert record.value_text == "فعالیت اصلی شرکت انتقال گاز"
        assert record.value_mr is None

    def test_missing_year_rejected(self, session):
        with pytest.raises(ManualInputError, match="does not exist"):
            create_manual_input(
                session, 999999, key="k", value_mr=1, reason="r", evidence="e", created_by="m"
            )


class TestTwoPersonApproval:
    def test_different_checker_approves(self, session):
        year = _year(session)
        record = _create(session, year)
        approved = approve_manual_input(session, record.id, approved_by="checker")
        session.commit()
        assert approved.status == "approved"
        assert approved.approved_by == "checker"
        assert verify_chain(session)

    def test_maker_cannot_approve_own(self, session):
        year = _year(session)
        record = _create(session, year, created_by="maker")
        with pytest.raises(ManualInputError, match="must differ from the maker"):
            approve_manual_input(session, record.id, approved_by="maker")

    def test_checker_required(self, session):
        year = _year(session)
        record = _create(session, year)
        with pytest.raises(ManualInputError, match="approved_by"):
            approve_manual_input(session, record.id, approved_by="")

    def test_only_pending_approvable(self, session):
        year = _year(session)
        record = _create(session, year)
        approve_manual_input(session, record.id, approved_by="checker")
        with pytest.raises(ManualInputError, match="pending"):
            approve_manual_input(session, record.id, approved_by="another")

    def test_audit_records_maker_and_checker(self, session):
        year = _year(session)
        record = _create(session, year, created_by="maker")
        approve_manual_input(session, record.id, approved_by="checker")
        session.commit()
        actions = {
            e.action: e.actor
            for e in session.scalars(
                select(AuditEntry).where(AuditEntry.action.like("manual_input.%"))
            )
        }
        assert actions["manual_input.create"] == "maker"
        assert actions["manual_input.approve"] == "checker"


class TestRejectAndResubmit:
    def test_reject_then_resubmit_new_version(self, session):
        year = _year(session)
        v1 = _create(session, year)
        reject_manual_input(session, v1.id, rejected_by="checker", reason="wrong figure")
        v2 = _create(session, year, value_mr=150_000)
        session.commit()
        assert v1.status == "rejected"
        assert v2.version == 2
        assert v2.status == "pending"
        approve_manual_input(session, v2.id, approved_by="checker")
        assert approved_inputs(session, year.id) == {"tax.paid": 150_000}

    def test_reject_requires_reason(self, session):
        year = _year(session)
        record = _create(session, year)
        with pytest.raises(ManualInputError, match="reason"):
            reject_manual_input(session, record.id, rejected_by="checker", reason="")


class TestApprovedInputs:
    def test_only_approved_returned(self, session):
        year = _year(session)
        approved_rec = _create(session, year, key="a", value_mr=1)
        approve_manual_input(session, approved_rec.id, approved_by="checker")
        _create(session, year, key="pending_key", value_mr=2)  # stays pending
        rejected = _create(session, year, key="rejected_key", value_mr=3)
        reject_manual_input(session, rejected.id, rejected_by="checker", reason="no")
        session.commit()
        assert approved_inputs(session, year.id) == {"a": 1}

    def test_latest_approved_version_wins(self, session):
        year = _year(session)
        v1 = _create(session, year, key="k", value_mr=10)
        approve_manual_input(session, v1.id, approved_by="checker")
        v2 = _create(session, year, key="k", value_mr=20)
        approve_manual_input(session, v2.id, approved_by="checker")
        session.commit()
        assert approved_inputs(session, year.id) == {"k": 20}

    def test_absent_key_omitted_not_zero(self, session):
        year = _year(session)
        assert approved_inputs(session, year.id) == {}

    def test_immutable_in_place_after_approval(self, session):
        year = _year(session)
        record = _create(session, year)
        approve_manual_input(session, record.id, approved_by="checker")
        session.commit()
        # An approved input cannot be re-approved or rejected (no in-place edit path).
        with pytest.raises(ManualInputError):
            approve_manual_input(session, record.id, approved_by="another")
        with pytest.raises(ManualInputError):
            reject_manual_input(session, record.id, rejected_by="another", reason="x")
        loaded = session.get(ManualInput, record.id)
        assert loaded.value_mr == 149_426
