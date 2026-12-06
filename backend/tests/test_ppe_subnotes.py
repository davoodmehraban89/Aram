"""Q7 part 3: PPE sub-notes (booklet 3.1 §3) — warehouse 10-13 / ownership 10-11.

Classification O (official-present, owner-provided breakdown absent from ledger).
Warehouse subtotal = Σregions; total = subtotal + transit. Ownership total = Σrows.
These tests prove the identities, the audited service path, and that the golden
fixture reproduces the official cells.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.ppe_subnotes import (
    OwnershipRow,
    WarehouseRegion,
    check_warehouse,
    ownership_total,
    parse_ownership_row,
    parse_region,
    warehouse_table,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.ppe_subnotes_build import build_ppe_subnotes

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "ppe_subnotes_1404.json"


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestWarehouse:
    def test_subtotal_and_total_identity(self):
        regions = [WarehouseRegion("71", "r8", 100, 90), WarehouseRegion("76", "r3", 200, 180)]
        t = warehouse_table(regions, 10, 5)
        assert t.subtotal_current == 300
        assert t.total_current == 310
        assert t.total_prior == 275
        assert check_warehouse(t, 300, 270, 310, 275)

    def test_check_fails_on_bad_total(self):
        regions = [WarehouseRegion("71", "r8", 100, 90)]
        t = warehouse_table(regions, 10, 5)
        assert not check_warehouse(t, 100, 90, 999, 95)


class TestOwnership:
    def test_total(self):
        rows = [OwnershipRow("land", 100.5, 100.5), OwnershipRow("building", 20.25, 20.25)]
        c, p = ownership_total(rows)
        assert c == pytest.approx(120.75)
        assert p == pytest.approx(120.75)


class TestFixtureIntegrity:
    @pytest.fixture()
    def doc(self):
        return json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_warehouse_identities(self, doc):
        wh = doc["warehouse"]
        regions = [parse_region(x) for x in wh["regions"]]
        t = warehouse_table(regions, wh["transit"]["current"], wh["transit"]["prior"])
        assert check_warehouse(
            t,
            wh["subtotal"]["current"],
            wh["subtotal"]["prior"],
            wh["total"]["current"],
            wh["total"]["prior"],
        )

    def test_warehouse_total_value(self, doc):
        wh = doc["warehouse"]
        regions = [parse_region(x) for x in wh["regions"]]
        t = warehouse_table(regions, wh["transit"]["current"], wh["transit"]["prior"])
        assert t.total_current == 13_458_304

    def test_ownership_total_matches(self, doc):
        own = doc["ownership"]
        rows = [parse_ownership_row(x) for x in own["rows"]]
        c, p = ownership_total(rows)
        assert int(c) == int(own["total"]["current"])
        assert int(p) == int(own["total"]["prior"])


class TestService:
    def test_build_audits_and_chain(self, session):
        fy = _year(session)
        regions = (WarehouseRegion("71", "r8", 100, 90),)
        result = build_ppe_subnotes(
            session,
            fy.id,
            regions=regions,
            transit_current=10,
            transit_prior=5,
            ownership_rows=(OwnershipRow("land", 100.0, 100.0),),
            actor="t",
        )
        assert result.warehouse.total_current == 110
        assert result.ownership_current == 100.0
        entries = session.query(AuditEntry).filter_by(action="warehouse_region_applied").all()
        assert len(entries) == 1
        assert verify_chain(session)
