"""Q2: official-workbook fixtures are golden/demo manual inputs (booklet 3.1 §3).

The fixtures transcribe owner-only figures (gas sales volumes in m³) from the
official workbook with provenance ``official_workbook_fixture``. They load through
the real two-person workflow, but a REAL year must never be approved on them —
``approve_year`` rejects the provenance. These tests prove the full vertical slice:
fixture integrity, two-person load, engine consumption, and the real-mode guard.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from aram_backend.models import AuditEntry, Company, FiscalYear, FiscalYearStatus
from aram_backend.services.approval import ApprovalError, approve_year
from aram_backend.services.audit import verify_chain
from aram_backend.services.manual_input import (
    FIXTURE_PROVENANCE,
    ManualInputError,
    approved_inputs,
    assert_no_fixture_inputs,
    create_manual_input,
    fixture_inputs,
    load_manual_input_fixtures,
)
from test_approval_gate import _balanced

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE_DIR = ROOT / "tests" / "golden" / "fixtures"
OFFICIAL = ROOT / "data" / "official_statements" / "financial_1404.xlsx"


def _year(session, year=1404):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=year)
    session.add(fy)
    session.flush()
    return fy


def _fixture_doc(year):
    return json.loads((FIXTURE_DIR / f"manual_inputs_{year}.json").read_text(encoding="utf-8"))


class TestFixtureIntegrity:
    @pytest.mark.parametrize("year", ["1404", "1403"])
    def test_fixture_provenance_and_source(self, year):
        doc = _fixture_doc(year)
        assert doc["provenance"] == FIXTURE_PROVENANCE
        assert doc["year"] == year
        assert doc["inputs"], "fixture must carry at least one owner-only input"
        for entry in doc["inputs"]:
            assert entry["provenance"] == FIXTURE_PROVENANCE
            assert entry["evidence"] and entry["reason"]
            assert entry["key"].startswith("note5.volume_m3.")

    @pytest.mark.parametrize("year,col", [("1404", 8), ("1403", 12)])
    def test_volumes_match_official_cells(self, year, col):
        """Every transcribed volume equals the official workbook cell it cites."""
        wb = load_workbook(OFFICIAL, read_only=True, data_only=True, keep_links=False)
        try:
            grid = next(
                list(ws.iter_rows(values_only=True)) for ws in wb.worksheets if ws.title == "10"
            )
        finally:
            wb.close()
        rows = {
            "provincial_gas_companies": 11,
            "nigc_karch_koupal": 12,
            "miscellaneous": 13,
            "nigc_export": 16,
        }
        for entry in _fixture_doc(year)["inputs"]:
            slug = entry["key"].rsplit(".", 1)[1]
            official = int(grid[rows[slug] - 1][col - 1])
            assert int(entry["value_text"]) == official

    def test_subtotal_identity(self):
        """Domestic components sum to the official subtotal (272,925,362,606 m³)."""
        vals = {
            e["key"].rsplit(".", 1)[1]: int(e["value_text"]) for e in _fixture_doc("1404")["inputs"]
        }
        domestic = (
            vals["provincial_gas_companies"] + vals["nigc_karch_koupal"] + vals["miscellaneous"]
        )
        assert domestic == 272_925_362_606


class TestFixtureLoad:
    def test_two_person_load_and_consumption(self, session):
        year = _year(session)
        entries = _fixture_doc("1404")["inputs"]
        records = load_manual_input_fixtures(
            session, year.id, entries, maker="preparer", checker="reviewer"
        )
        session.commit()
        assert len(records) == len(entries)
        assert all(r.status == "approved" for r in records)
        assert all(r.created_by == "preparer" and r.approved_by == "reviewer" for r in records)
        assert all(r.provenance == FIXTURE_PROVENANCE for r in records)
        consumed = approved_inputs(session, year.id)
        assert consumed["note5.volume_m3.provincial_gas_companies"] == "245966531777"
        assert verify_chain(session)

    def test_maker_equals_checker_rejected(self, session):
        year = _year(session)
        with pytest.raises(ManualInputError, match="must differ"):
            load_manual_input_fixtures(
                session, year.id, _fixture_doc("1404")["inputs"], maker="same", checker="same"
            )

    def test_fixture_inputs_listed(self, session):
        year = _year(session)
        load_manual_input_fixtures(
            session, year.id, _fixture_doc("1404")["inputs"], maker="m", checker="c"
        )
        session.flush()
        assert len(fixture_inputs(session, year.id)) == 4
        with pytest.raises(ManualInputError, match="fixture"):
            assert_no_fixture_inputs(session, year.id)


class TestProvenance:
    def test_unknown_provenance_rejected(self, session):
        year = _year(session)
        with pytest.raises(ManualInputError, match="provenance"):
            create_manual_input(
                session,
                year.id,
                key="k",
                value_mr=1,
                reason="r",
                evidence="e",
                created_by="m",
                provenance="bogus",
            )

    def test_default_provenance_is_owner_document(self, session):
        year = _year(session)
        rec = create_manual_input(
            session, year.id, key="k", value_mr=1, reason="r", evidence="e", created_by="m"
        )
        assert rec.provenance == "owner_document"


class TestRealModeGuard:
    def test_fixture_blocks_real_approval(self, session):
        """A complete, control-clean year still cannot be approved on a fixture."""
        year, _ = _balanced(session)
        load_manual_input_fixtures(
            session, year.id, _fixture_doc("1404")["inputs"], maker="preparer", checker="reviewer"
        )
        session.flush()
        with pytest.raises(ApprovalError, match="fixture inputs present"):
            approve_year(session, year.id, actor="owner")
        assert year.status == FiscalYearStatus.DRAFT
        refusal = (
            session.query(AuditEntry)
            .filter_by(action="approve")
            .order_by(AuditEntry.id.desc())
            .first()
        )
        assert refusal is not None  # the refused decision is audited (payload hashed)
        assert verify_chain(session)

    def test_owner_document_does_not_trip_guard(self, session):
        """Real owner evidence passes the fixture guard and the year approves."""
        year, _ = _balanced(session)
        rec = create_manual_input(
            session,
            year.id,
            key="note5.volume_m3.provincial_gas_companies",
            value_text="245966531777",
            reason="owner volume confirmation",
            evidence="signed owner letter 1404-07",
            created_by="preparer",
            provenance="signed_confirmation",
        )
        from aram_backend.services.manual_input import approve_manual_input

        approve_manual_input(session, rec.id, approved_by="reviewer")
        session.flush()
        assert_no_fixture_inputs(session, year.id)  # no raise
        result = approve_year(session, year.id, actor="owner")
        assert result.approved
        assert year.status == FiscalYearStatus.APPROVED
