"""Phase 3 acceptance: note engine evaluates formulas against real balances."""

from __future__ import annotations

import pytest

from aram_backend.models import NoteRow
from aram_backend.services.note_engine import NoteEngineError, evaluate_note, evaluate_year_notes
from test_statement_build import _balance, _note, _setup


def _row(session, note, order, label, formula):
    r = NoteRow(note_id=note.id, row_order=order, label=label, formula_logic=formula)
    session.add(r)
    session.flush()
    return r


def _seed(session):
    year, source = _setup(session)
    _balance(session, year, source, "148348", 100, 3)
    _balance(session, year, source, "241001", -60, 4)
    session.flush()
    return year


class TestNoteEngine:
    def test_rows_with_account_and_subtotal(self, session):
        year = _seed(session)
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _row(session, note, 0, "حساب نقد", 'acct("148348")')
        _row(session, note, 1, "پرداختنی", 'acct("241001")')
        _row(session, note, 2, "جمع", "sum(row(0), row(1))")
        session.flush()
        result = evaluate_note(session, note.id)
        values = [r["value"] for r in result["rows"]]
        assert values == ["100", "-60", "40"]
        assert result["rows"][0]["accounts_referenced"] == ["148348"]

    def test_cross_note_reference(self, session):
        year = _seed(session)
        n6 = _note(session, year, "6", "نقد", "BS", "Assets")
        _row(session, n6, 0, "نقد", 'acct("148348")')
        n7 = _note(session, year, "7", "مشتق", "BS", "Assets")
        _row(session, n7, 0, "مشتق", 'note("6", 0) + 5')
        session.flush()
        result = evaluate_note(session, n7.id)
        assert result["rows"][0]["value"] == "105"

    def test_circular_reference_detected(self, session):
        year = _seed(session)
        n6 = _note(session, year, "6", "الف", "BS", "Assets")
        _row(session, n6, 0, "a", 'note("7", 0)')
        n7 = _note(session, year, "7", "ب", "BS", "Assets")
        _row(session, n7, 0, "b", 'note("6", 0)')
        session.flush()
        with pytest.raises(NoteEngineError, match="circular"):
            evaluate_note(session, n6.id)

    def test_forward_row_reference_rejected(self, session):
        year = _seed(session)
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _row(session, note, 0, "bad", "row(1)")
        _row(session, note, 1, "x", 'acct("148348")')
        session.flush()
        with pytest.raises(NoteEngineError):
            evaluate_note(session, note.id)

    def test_unknown_account_rejected(self, session):
        year = _seed(session)
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _row(session, note, 0, "bad", 'acct("999999")')
        session.flush()
        with pytest.raises(NoteEngineError):
            evaluate_note(session, note.id)

    def test_evaluate_year_notes(self, session):
        year = _seed(session)
        note = _note(session, year, "6", "نقد", "BS", "Assets")
        _row(session, note, 0, "نقد", 'acct("148348")')
        session.flush()
        results = evaluate_year_notes(session, year.id)
        assert len(results) == 1
        assert results[0]["rows"][0]["value"] == "100"


class TestNoteEngineApi:
    def test_create_rows_and_evaluate(self, api_client):
        c = api_client
        year_id = c.post(
            "/api/v1/companies", json={"code": "N3", "name": "x", "year": 1404}
        ).json()["year_id"]
        csv = (
            "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
            "8348,14,نقد,1404,O,,,,,0,100,0,100\n"
        ).encode()
        c.post(f"/api/v1/years/{year_id}/ledger", files={"file": ("l.csv", csv, "text/csv")})
        note_id = c.post(
            f"/api/v1/years/{year_id}/notes",
            json={"note_number": "6", "title": "نقد", "statement": "BS", "section": "Assets"},
        ).json()["note_id"]
        r = c.post(
            f"/api/v1/years/{year_id}/notes/{note_id}/rows",
            json={"row_order": 0, "label": "نقد", "formula_logic": 'acct("148348")'},
        )
        assert r.status_code == 200, r.text
        r = c.get(f"/api/v1/notes/{note_id}/evaluate")
        assert r.status_code == 200, r.text
        assert r.json()["rows"][0]["value"] == "100"

    def test_invalid_formula_rejected_on_create(self, api_client):
        c = api_client
        year_id = c.post(
            "/api/v1/companies", json={"code": "N4", "name": "x", "year": 1404}
        ).json()["year_id"]
        note_id = c.post(
            f"/api/v1/years/{year_id}/notes",
            json={"note_number": "6", "title": "نقد", "statement": "BS", "section": "Assets"},
        ).json()["note_id"]
        r = c.post(
            f"/api/v1/years/{year_id}/notes/{note_id}/rows",
            json={"row_order": 0, "label": "bad", "formula_logic": "__import__('os')"},
        )
        assert r.status_code == 422
