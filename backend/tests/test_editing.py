"""Phase 5 editability: update/delete notes, mappings, note rows (Draft-guarded).

Covers the owner's requirement that codes/accounts/notes/subnotes be editable, and
proves edits are refused on a locked year (D-07) with HTTP 409.
"""

from __future__ import annotations

_BALANCED_CSV = (
    "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
    "8348,14,نقد,1404,O,,,,,0,100,0,100\n"
    "1001,24,پرداختنی,1404,O,,,,,0,0,100,-100\n"
).encode()


def _year(client):
    return client.post(
        "/api/v1/companies", json={"code": "ED", "name": "شرکت", "year": 1404}
    ).json()["year_id"]


def _note(client, year_id, number="10", title="دارایی", statement="BS", section="Assets"):
    return client.post(
        f"/api/v1/years/{year_id}/notes",
        json={"note_number": number, "title": title, "statement": statement, "section": section},
    ).json()["note_id"]


class TestNoteEditing:
    def test_update_note(self, api_client):
        y = _year(api_client)
        n = _note(api_client, y)
        r = api_client.put(
            f"/api/v1/years/{y}/notes/{n}", json={"title": "عنوان جدید", "section": "Liabilities"}
        )
        assert r.status_code == 200, r.text
        assert r.json()["title"] == "عنوان جدید"

    def test_delete_note_cascades_rows(self, api_client):
        y = _year(api_client)
        n = _note(api_client, y)
        api_client.post(
            f"/api/v1/years/{y}/notes/{n}/rows",
            json={"row_order": 0, "label": "جمع", "formula_logic": None},
        )
        r = api_client.delete(f"/api/v1/years/{y}/notes/{n}")
        assert r.status_code == 200, r.text
        assert api_client.get(f"/api/v1/notes/{n}/rows").status_code == 404

    def test_delete_note_with_mapping_refused(self, api_client):
        y = _year(api_client)
        n = _note(api_client, y)
        api_client.post(
            f"/api/v1/years/{y}/mappings", json={"account_code": "148348", "target_note_id": n}
        )
        r = api_client.delete(f"/api/v1/years/{y}/notes/{n}")
        assert r.status_code == 409

    def test_update_missing_note_404(self, api_client):
        y = _year(api_client)
        assert (
            api_client.put(f"/api/v1/years/{y}/notes/999", json={"title": "x"}).status_code == 404
        )


class TestMappingEditing:
    def test_update_and_delete_mapping(self, api_client):
        y = _year(api_client)
        n1 = _note(api_client, y, "10")
        n2 = _note(api_client, y, "11")
        m = api_client.post(
            f"/api/v1/years/{y}/mappings", json={"account_code": "148348", "target_note_id": n1}
        ).json()["mapping_id"]
        r = api_client.put(f"/api/v1/years/{y}/mappings/{m}", json={"target_note_id": n2})
        assert r.status_code == 200, r.text
        r = api_client.delete(f"/api/v1/years/{y}/mappings/{m}")
        assert r.status_code == 200, r.text

    def test_update_mapping_to_foreign_note_404(self, api_client):
        y = _year(api_client)
        n = _note(api_client, y)
        m = api_client.post(
            f"/api/v1/years/{y}/mappings", json={"account_code": "148348", "target_note_id": n}
        ).json()["mapping_id"]
        assert (
            api_client.put(
                f"/api/v1/years/{y}/mappings/{m}", json={"target_note_id": 999}
            ).status_code
            == 404
        )


class TestNoteRowEditing:
    def test_update_row_formula_valid_and_invalid(self, api_client):
        y = _year(api_client)
        n = _note(api_client, y)
        row = api_client.post(
            f"/api/v1/years/{y}/notes/{n}/rows",
            json={"row_order": 0, "label": "جمع", "formula_logic": None},
        ).json()["row_id"]
        r = api_client.put(
            f"/api/v1/years/{y}/notes/{n}/rows/{row}",
            json={"label": "جمع کل", "formula_logic": 'acct("148348")'},
        )
        assert r.status_code == 200, r.text
        bad = api_client.put(
            f"/api/v1/years/{y}/notes/{n}/rows/{row}", json={"formula_logic": "acct("}
        )
        assert bad.status_code == 422

    def test_delete_row(self, api_client):
        y = _year(api_client)
        n = _note(api_client, y)
        row = api_client.post(
            f"/api/v1/years/{y}/notes/{n}/rows",
            json={"row_order": 0, "label": "جمع", "formula_logic": None},
        ).json()["row_id"]
        assert api_client.delete(f"/api/v1/years/{y}/notes/{n}/rows/{row}").status_code == 200


class TestLockedYearEditing:
    def test_edit_locked_year_refused_409(self, api_client):
        # Bootstrap admin, import a balanced ledger, map, approve, lock.
        api_client.post("/api/v1/users", json={"username": "root", "password": "supersecret"})
        y = _year(api_client)
        api_client.post(
            f"/api/v1/years/{y}/ledger", files={"file": ("ledger.csv", _BALANCED_CSV, "text/csv")}
        )
        n_a = _note(api_client, y, "6", "نقد", "BS", "Assets")
        n_l = _note(api_client, y, "10", "پرداختنی", "BS", "Liabilities")
        api_client.post(
            f"/api/v1/years/{y}/mappings", json={"account_code": "148348", "target_note_id": n_a}
        )
        api_client.post(
            f"/api/v1/years/{y}/mappings", json={"account_code": "241001", "target_note_id": n_l}
        )
        ap = api_client.post(f"/api/v1/years/{y}/approve", json={"actor": "root"})
        assert ap.status_code == 200 and ap.json()["approved"] is True, ap.text
        lk = api_client.post(f"/api/v1/years/{y}/lock", json={"actor": "root"})
        assert lk.status_code == 200, lk.text
        # Editing a note on the locked year is refused by the D-07 guard.
        r = api_client.put(f"/api/v1/years/{y}/notes/{n_a}", json={"title": "تغییر"})
        assert r.status_code == 409, r.text
