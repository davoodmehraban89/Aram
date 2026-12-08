"""PH1-03a baseline: a control-clean stale build must not be approved."""

from sqlalchemy import select

from aram_backend.models import FiscalYearStatus, LedgerBalance
from aram_backend.services.approval import approve_year
from test_approval_gate import _balanced


def test_source_edit_requires_rebuild(session):
    year, _ = _balanced(session)
    session.commit()
    row = session.scalar(select(LedgerBalance).where(LedgerBalance.year_id == year.id))
    row.account_name = "Changed after attested build"
    session.commit()
    import pytest

    from aram_backend.services.approval import AuditedApprovalRefusal

    with pytest.raises(AuditedApprovalRefusal):
        approve_year(session, year.id, actor="synthetic-reviewer")
    assert year.status == FiscalYearStatus.DRAFT


def test_unchanged_build_can_approve(session):
    year, _ = _balanced(session)
    session.commit()
    assert approve_year(session, year.id, actor="synthetic-reviewer").approved


def test_http_refusal_durable_then_rebuild_allows_approval(api_client):
    from sqlalchemy.orm import Session

    from aram_backend.database import get_session
    from aram_backend.main import app
    from aram_backend.models import AuditEntry, FiscalYear
    from aram_backend.services.audit import verify_chain
    from aram_backend.services.statement_build import build_statements

    generator = app.dependency_overrides[get_session]()
    with next(generator) as db:
        year, _ = _balanced(db)
        db.commit()
        year_id, engine = year.id, db.get_bind()
        row = db.scalar(select(LedgerBalance).where(LedgerBalance.year_id == year.id))
        row.account_name = "Changed after build"
        db.commit()
    generator.close()
    response = api_client.post(f"/api/v1/years/{year_id}/approve")
    assert response.status_code == 422
    with Session(engine) as fresh:
        assert fresh.get(FiscalYear, year_id).status == FiscalYearStatus.DRAFT
        refusal = fresh.scalar(
            select(AuditEntry).where(AuditEntry.action == "approve").order_by(AuditEntry.id.desc())
        )
        assert refusal.payload_json["reason"] == "build_inputs_changed"
        assert verify_chain(fresh)
        build_statements(fresh, year_id)
        fresh.commit()
    assert api_client.post(f"/api/v1/years/{year_id}/approve").json()["approved"]


def test_note_change_requires_rebuild(session):
    import pytest

    from aram_backend.models import NoteDefinition
    from aram_backend.services.approval import AuditedApprovalRefusal

    year, _ = _balanced(session)
    session.commit()
    note = session.scalar(select(NoteDefinition).where(NoteDefinition.year_id == year.id))
    note.title = "Changed title after build"
    session.commit()
    with pytest.raises(AuditedApprovalRefusal):
        approve_year(session, year.id)
    assert year.status == FiscalYearStatus.DRAFT


def test_unknown_legacy_attestation_fails_closed(session):
    import pytest

    from aram_backend.models import FinancialStatement, StatementLine
    from aram_backend.services.approval import AuditedApprovalRefusal

    year, _ = _balanced(session)
    session.commit()
    original = session.scalar(
        select(FinancialStatement).where(FinancialStatement.year_id == year.id)
    )
    legacy = FinancialStatement(
        year_id=year.id, statement_type=original.statement_type, version=original.version + 1
    )
    session.add(legacy)
    session.flush()
    for line in original.lines:
        session.add(
            StatementLine(
                statement_id=legacy.id,
                line_order=line.line_order,
                line_label=line.line_label,
                target_note_id=line.target_note_id,
                mapped_total=line.mapped_total,
            )
        )
    session.commit()
    with pytest.raises(AuditedApprovalRefusal):
        approve_year(session, year.id)
    assert year.status == FiscalYearStatus.DRAFT


def test_new_import_requires_rebuild(session):
    import pytest
    from sqlalchemy import inspect

    from aram_backend.services.approval import AuditedApprovalRefusal

    year, _ = _balanced(session)
    session.commit()
    rows = list(session.scalars(select(LedgerBalance).where(LedgerBalance.year_id == year.id)))
    for row in rows:
        copied = {
            c.key: getattr(row, c.key)
            for c in inspect(LedgerBalance).columns
            if c.key not in {"id", "created_at", "updated_at"}
        }
        copied["import_version"] = 2
        session.add(LedgerBalance(**copied))
    session.commit()
    with pytest.raises(AuditedApprovalRefusal):
        approve_year(session, year.id)
    assert year.status == FiscalYearStatus.DRAFT


def test_documented_adjustment_arguments_preserved(session):
    from aram_backend.domain.adjustment import Adjustment
    from aram_backend.services.statement_build import build_statements

    year, _ = _balanced(session)
    build_statements(
        session,
        year.id,
        adjustments=(
            Adjustment(
                note_number="6",
                statement="BS",
                amount_mr=0,
                kind="derived",
                reason="Synthetic documented zero",
                evidence="synthetic evidence",
            ),
        ),
    )
    session.commit()
    assert approve_year(session, year.id).approved
