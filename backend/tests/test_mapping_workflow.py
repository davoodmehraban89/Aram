"""Phase 2 acceptance: mapping Excel I/O, unknown queue, approval gate, carry-forward."""

from __future__ import annotations

from io import BytesIO

import pytest
from openpyxl import load_workbook

from aram_backend.models import Company, FiscalYear, FiscalYearStatus, MappingRule, NoteDefinition
from aram_backend.services.approval import ApprovalError, approve_year
from aram_backend.services.mapping_io import (
    export_mappings_workbook,
    import_mappings_workbook,
)
from aram_backend.services.mapping_workflow import (
    CarryForwardError,
    carry_forward_mappings,
    unknown_accounts,
)
from test_statement_build import _balance, _map, _note, _setup


def _balanced_mapped(session):
    """A ledger that satisfies C-01..C-04 once mapped (debit==credit, sum closing 0)."""
    year, source = _setup(session)
    _balance(session, year, source, "148348", 100, 3)  # asset, debit 100
    _balance(session, year, source, "241001", -60, 4)  # liability, credit 60
    _balance(session, year, source, "341001", -40, 5)  # equity, credit 40
    n_a = _note(session, year, "6", "نقد", "BS", "Assets")
    n_l = _note(session, year, "10", "پرداختنی", "BS", "Liabilities")
    n_e = _note(session, year, "12", "سرمایه", "BS", "Equity")
    _map(session, year, "148348", n_a)
    _map(session, year, "241001", n_l)
    _map(session, year, "341001", n_e)
    session.flush()
    return year


class TestMappingIo:
    def test_export_import_roundtrip(self, session):
        year = _balanced_mapped(session)
        data = export_mappings_workbook(session, year.id)
        wb = load_workbook(BytesIO(data))
        ws = wb["Mappings"]
        rows = list(ws.iter_rows(values_only=True))
        assert rows[0][0] == "account_code"
        assert len(rows) == 4  # header + 3 mappings
        wb.close()

        # Import into a fresh year reproduces the mappings.
        company = Company(code="RT", name="x")
        session.add(company)
        session.flush()
        year2 = FiscalYear(company_id=company.id, year=1405)
        session.add(year2)
        session.flush()
        result = import_mappings_workbook(session, year2.id, data)
        session.commit()
        assert result.created == 3
        assert result.notes_created == 3
        assert not result.errors
        rules = session.query(MappingRule).filter_by(year_id=year2.id).count()
        assert rules == 3

    def test_import_invalid_row_reported_not_committed(self, session):
        year, _ = _setup(session)
        wb = load_workbook(BytesIO(export_mappings_workbook(session, year.id)))
        # Build a workbook with one valid + one invalid row.
        from openpyxl import Workbook

        out = Workbook()
        ws = out.active
        ws.title = "Mappings"
        ws.append(
            [
                "account_code",
                "account_name",
                "target_note_number",
                "statement",
                "section",
                "mapping_type",
            ]
        )
        ws.append(["148348", "نقد", "6", "BS", "Assets", "closing"])
        ws.append(["999999", "بد", "7", "INVALID", "Assets", "closing"])
        buf = BytesIO()
        out.save(buf)
        wb.close()
        result = import_mappings_workbook(session, year.id, buf.getvalue())
        session.commit()
        assert result.created == 1
        assert len(result.errors) == 1
        assert "invalid statement" in result.errors[0]


class TestUnknownQueue:
    def test_queue_lists_unmapped_active_accounts(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        _balance(session, year, source, "241001", -60, 4)
        session.flush()
        queue = unknown_accounts(session, year.id)
        codes = {item["account_full_code"] for item in queue}
        assert codes == {"148348", "241001"}

    def test_mapping_removes_from_queue(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _map(session, year, "148348", note)
        session.flush()
        assert unknown_accounts(session, year.id) == []


class TestApproval:
    def test_approval_blocked_by_unmapped(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        session.flush()
        result = approve_year(session, year.id)
        assert not result.approved
        assert any(r.code == "C-04" for r in result.blocking)
        assert year.status == FiscalYearStatus.DRAFT

    def test_approval_succeeds_on_clean_ledger(self, session):
        # R2: a "clean ledger" now means every ERROR control can run and pass.
        from test_approval_gate import _balanced

        year, _ = _balanced(session)
        result = approve_year(session, year.id, actor="reviewer")
        session.commit()
        assert result.approved
        assert year.status == FiscalYearStatus.APPROVED
        from aram_backend.services.audit import verify_chain

        assert verify_chain(session)

    def test_approval_rejected_on_non_draft(self, session):
        from test_approval_gate import _balanced

        year, _ = _balanced(session)
        approve_year(session, year.id)
        session.commit()
        with pytest.raises(ApprovalError):
            approve_year(session, year.id)


class TestCarryForward:
    def test_copies_notes_and_mappings(self, session):
        source_year = _balanced_mapped(session)
        company = Company(code="CF", name="x")
        session.add(company)
        session.flush()
        target = FiscalYear(company_id=company.id, year=1405)
        session.add(target)
        session.flush()
        result = carry_forward_mappings(session, source_year.id, target.id)
        session.commit()
        assert result.notes_created == 3
        assert result.mappings_created == 3
        assert session.query(NoteDefinition).filter_by(year_id=target.id).count() == 3
        assert session.query(MappingRule).filter_by(year_id=target.id).count() == 3

    def test_carry_forward_idempotent(self, session):
        source_year = _balanced_mapped(session)
        company = Company(code="CF2", name="x")
        session.add(company)
        session.flush()
        target = FiscalYear(company_id=company.id, year=1405)
        session.add(target)
        session.flush()
        carry_forward_mappings(session, source_year.id, target.id)
        session.commit()
        again = carry_forward_mappings(session, source_year.id, target.id)
        session.commit()
        assert again.notes_created == 0
        assert again.mappings_created == 0

    def test_carry_forward_rejects_non_draft_target(self, session):
        source_year = _balanced_mapped(session)
        company = Company(code="CF3", name="x")
        session.add(company)
        session.flush()
        target = FiscalYear(company_id=company.id, year=1405)
        session.add(target)
        session.flush()
        target.status = FiscalYearStatus.APPROVED
        session.commit()
        with pytest.raises(CarryForwardError):
            carry_forward_mappings(session, source_year.id, target.id)


class TestPhase2Api:
    def test_mapping_export_import_and_approve(self, api_client):
        c = api_client
        year_id = c.post(
            "/api/v1/companies", json={"code": "P2", "name": "x", "year": 1404}
        ).json()["year_id"]
        csv = (
            "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
            "8348,14,نقد,1404,O,,,,,0,100,0,100\n"
            "1001,24,پرداختنی,1404,O,,,,,0,0,60,-60\n"
            "1001,34,سرمایه,1404,O,,,,,0,0,40,-40\n"
        ).encode()
        c.post(f"/api/v1/years/{year_id}/ledger", files={"file": ("l.csv", csv, "text/csv")})

        # Unknown queue initially has 3 accounts.
        q = c.get(f"/api/v1/years/{year_id}/unknown-accounts").json()
        assert q["count"] == 3

        # Approval blocked while unmapped.
        blocked = c.post(f"/api/v1/years/{year_id}/approve", json={"actor": "r"}).json()
        assert blocked["approved"] is False

        # Import a mapping workbook covering all three accounts.
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "Mappings"
        ws.append(
            [
                "account_code",
                "account_name",
                "target_note_number",
                "statement",
                "section",
                "mapping_type",
            ]
        )
        ws.append(["148348", "نقد", "6", "BS", "Assets", "closing"])
        ws.append(["241001", "پرداختنی", "10", "BS", "Liabilities", "closing"])
        ws.append(["341001", "سرمایه", "12", "BS", "Equity", "closing"])
        buf = BytesIO()
        wb.save(buf)
        r = c.post(
            f"/api/v1/years/{year_id}/mappings/import",
            files={
                "file": (
                    "mappings.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["created"] == 3

        # Export round-trips.
        exp = c.get(f"/api/v1/years/{year_id}/mappings/export")
        assert exp.status_code == 200
        assert len(exp.content) > 0

        # Mapping alone no longer approves a year (R2): C-05..C-12 still block
        # because this year has no prior year, no designated notes, no statements.
        blocked_now = c.post(f"/api/v1/years/{year_id}/approve", json={}).json()
        assert blocked_now["approved"] is False
        assert {"C-05", "C-06", "C-10"} <= {b["code"] for b in blocked_now["blocking"]}
        # C-03/C-04 are cleared by the imported mappings, which is what this test owns.
        pre = c.get(f"/api/v1/years/{year_id}/preflight").json()
        by_code = {ctl["code"]: ctl for ctl in pre["controls"]}
        assert by_code["C-03"]["passed"] and by_code["C-04"]["passed"]

    def test_complete_year_approves_via_api(self, api_client):
        from helpers_complete_year import complete_year_via_api

        year_id, _ = complete_year_via_api(api_client, code="P2C")
        ok = api_client.post(f"/api/v1/years/{year_id}/approve", json={}).json()
        assert ok["approved"] is True, ok


class TestMappingWorkflowNegative:
    def test_carry_forward_nonexistent_target_raises(self, session):
        source_year = _balanced_mapped(session)
        with pytest.raises(CarryForwardError):
            carry_forward_mappings(session, source_year.id, 999999)

    def test_unknown_queue_excludes_inactive_accounts(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 0, 3)  # all-zero -> inactive
        session.flush()
        assert unknown_accounts(session, year.id) == []

    def test_unknown_queue_aggregates_raw_rows(self, session):
        year, source = _setup(session)
        _balance(session, year, source, "148348", 100, 3)
        _balance(session, year, source, "148348", 200, 4)  # same account, second raw row
        session.flush()
        queue = unknown_accounts(session, year.id)
        assert len(queue) == 1  # deduped by account
        assert queue[0]["account_full_code"] == "148348"
        assert queue[0]["closing"] == "300"  # aggregated in compute layer
        assert queue[0]["row_count"] == 2

    def test_mapping_import_empty_workbook_raises(self, session):
        from io import BytesIO

        from openpyxl import Workbook

        from aram_backend.services.mapping_io import MappingImportError

        year, _ = _setup(session)
        wb = Workbook()
        wb.active.title = "Mappings"  # header-less
        buf = BytesIO()
        wb.save(buf)
        with pytest.raises(MappingImportError):
            import_mappings_workbook(session, year.id, buf.getvalue())
