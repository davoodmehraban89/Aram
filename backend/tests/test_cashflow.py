"""Q4: cash-flow statement (booklet 3.1 §3) — domain, service, fixture integrity.

The CF statement assembles documented operating/investing/financing lines + opening
cash + FX into the closing-cash identity. These tests prove the arithmetic, the
identity, validation, the audited service path, and that the golden fixture
reproduces the six scored CF cells + subtotals.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aram_backend.domain.cashflow import (
    CashflowError,
    CashflowLine,
    assemble_cashflow,
    check_closing,
    parse_lines,
)
from aram_backend.models import AuditEntry, Company, FiscalYear
from aram_backend.services.audit import verify_chain
from aram_backend.services.cashflow_build import build_cashflow

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE = ROOT / "tests" / "golden" / "fixtures" / "cashflow_1404.json"


def _line(label, note, section, amount, reason="r", evidence="e"):
    return {
        "label": label,
        "note": note,
        "section": section,
        "amount_mr": amount,
        "reason": reason,
        "evidence": evidence,
    }


def _year(session):
    company = Company(code="A1", name="نمونه")
    session.add(company)
    session.flush()
    fy = FiscalYear(company_id=company.id, year=1404)
    session.add(fy)
    session.flush()
    return fy


class TestAssemble:
    def test_sections_and_identity(self):
        lines = parse_lines(
            [
                _line("ops", "23", "operating", 99_230_533),
                _line("tax", "20-1", "operating", -149_426),
                _line("ppe", "14", "investing", -82_458_602),
                _line("intangible", "11", "investing", -52_212),
                _line("dividends", "21", "financing", 0),
            ]
        )
        result = assemble_cashflow(lines, opening_cash=3_368_287, fx_effect=12_556)
        assert result.net_operating == 99_081_107
        assert result.net_investing == -82_510_814
        assert result.net_financing == 0
        assert result.net_change == 16_570_293
        assert result.closing_cash == 19_951_136
        assert check_closing(result, 19_951_136)
        assert not check_closing(result, 19_951_137)

    def test_empty_lines_opening_plus_fx(self):
        result = assemble_cashflow((), opening_cash=100, fx_effect=5)
        assert result.net_change == 0
        assert result.closing_cash == 105

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda line: line.update(section="bogus"),
            lambda line: line.update(amount_mr="x"),
            lambda line: line.update(reason=""),
            lambda line: line.update(evidence=""),
            lambda line: line.pop("label"),
        ],
    )
    def test_invalid_line_rejected(self, mutate):
        line = _line("x", "23", "operating", 1)
        mutate(line)
        with pytest.raises(CashflowError):
            parse_lines([line])

    def test_lines_must_be_list(self):
        with pytest.raises(CashflowError):
            parse_lines({})

    def test_unknown_section_blocks_instead_of_keyerror(self):
        """A line whose section is not operating/investing/financing blocks loudly."""
        line = CashflowLine(
            label="x", note="23", section="Operating", amount_mr=1, reason="r", evidence="e"
        )
        with pytest.raises(CashflowError, match="section"):
            assemble_cashflow((line,), opening_cash=0, fx_effect=0)


class TestService:
    def test_audits_lines_and_closing(self, session):
        year = _year(session)
        lines = parse_lines(
            [
                _line("ops", "23", "operating", 99_230_533),
                _line("tax", "20-1", "operating", -149_426),
                _line("ppe", "14", "investing", -82_510_814),
            ]
        )
        result = build_cashflow(
            session,
            year.id,
            lines=lines,
            opening_cash=3_368_287,
            fx_effect=12_556,
            expected_closing=19_951_136,
            actor="owner",
        )
        session.commit()
        assert result.closing_ok
        assert result.result.closing_cash == 19_951_136
        actions = [a.action for a in session.query(AuditEntry).all()]
        assert actions.count("cashflow_line_applied") == 3
        assert verify_chain(session)

    def test_closing_mismatch_flagged(self, session):
        year = _year(session)
        result = build_cashflow(
            session, year.id, lines=(), opening_cash=100, fx_effect=5, expected_closing=999
        )
        assert not result.closing_ok


class TestFixtureIntegrity:
    def test_fixture_reproduces_six_cells_and_subtotals(self):
        doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
        assert doc["provenance"] == "official_workbook_fixture"
        lines = parse_lines(doc["lines"])
        result = assemble_cashflow(
            lines, opening_cash=doc["opening_cash"], fx_effect=doc["fx_effect"]
        )
        by_note = {line.note: line.amount_mr for line in lines}
        built = {
            "23": by_note["23"],
            "20-1": by_note["20-1"],
            "10": by_note["10"],
            "15": result.opening_cash,
            "46268": result.fx_effect,
            "24": doc["non_cash_transactions"],
        }
        for note, meta in doc["official_cells"].items():
            assert built[note] == meta["value"], note
        assert result.net_operating == doc["official_subtotals"]["net_operating"]
        assert result.net_investing == doc["official_subtotals"]["net_investing"]
        assert result.net_change == doc["official_subtotals"]["net_change"]
        assert check_closing(result, doc["closing_cash"])
