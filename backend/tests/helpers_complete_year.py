"""Build a *complete* fiscal year through the public API (R2).

Since R2 every ERROR control must actually run before a year can be approved, a
test that wants a successful approval needs a real prior year, carried-forward
openings, designated cash / retained-earnings notes and built statements. This
helper does exactly that through the API, so it also proves the API surface is
sufficient — no direct DB writes.
"""

from __future__ import annotations

_HEADER = (
    "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
)


def _csv(rows):
    return (_HEADER + "".join(rows)).encode()


def _prior_csv(year):
    return _csv(
        [
            f"8348,14,نقد,{year},O,,,,,0,100,0,100\n",
            f"1001,24,پرداختنی,{year},O,,,,,0,0,60,-60\n",
            f"1001,34,سرمایه,{year},O,,,,,0,0,40,-40\n",
        ]
    )


def _current_csv(year):
    # Opening == prior closing, no movement: every identity holds exactly.
    return _csv(
        [
            f"8348,14,نقد,{year},O,,,,,100,0,0,100\n",
            f"1001,24,پرداختنی,{year},O,,,,,-60,0,0,-60\n",
            f"1001,34,سرمایه,{year},O,,,,,-40,0,0,-40\n",
            f"1001,54,درآمد,{year},O,,,,,0,0,0,0\n",
            f"1001,64,جریان نقد,{year},O,,,,,0,0,0,0\n",
        ]
    )


def _upload(client, year_id, payload, name):
    response = client.post(
        f"/api/v1/years/{year_id}/ledger", files={"file": (name, payload, "text/csv")}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _note(client, year_id, number, title, statement, section, role=None):
    body = {
        "note_number": number,
        "title": title,
        "statement": statement,
        "section": section,
    }
    if role:
        body["role"] = role
    response = client.post(f"/api/v1/years/{year_id}/notes", json=body)
    assert response.status_code == 200, response.text
    return response.json()["note_id"]


def complete_year_via_api(client, *, code="CY", prior_year=1403, year=1404):
    """Return ``(year_id, note_ids)`` for a year whose 15 controls all pass."""
    created = client.post(
        "/api/v1/companies", json={"code": code, "name": "شرکت", "year": prior_year}
    ).json()
    company_id, prior_id = created["company_id"], created["year_id"]
    _upload(client, prior_id, _prior_csv(prior_year), "prior.csv")

    current = client.post(
        f"/api/v1/companies/{company_id}/years", json={"year": year}
    )
    assert current.status_code == 200, current.text
    year_id = current.json()["year_id"]
    _upload(client, year_id, _current_csv(year), "current.csv")

    notes = {
        "cash": _note(client, year_id, "6", "نقد", "BS", "Assets", "cash"),
        "payable": _note(client, year_id, "10", "پرداختنی", "BS", "Liabilities"),
        "equity": _note(client, year_id, "12", "سرمایه", "BS", "Equity", "retained_earnings"),
        "revenue": _note(client, year_id, "20", "درآمد", "IS", "Revenue"),
        "cf": _note(client, year_id, "23", "جریان نقد", "CF", "Operating"),
    }
    for account, key in (
        ("148348", "cash"),
        ("241001", "payable"),
        ("341001", "equity"),
        ("541001", "revenue"),
        ("641001", "cf"),
    ):
        response = client.post(
            f"/api/v1/years/{year_id}/mappings",
            json={"account_code": account, "target_note_id": notes[key]},
        )
        assert response.status_code == 200, response.text

    built = client.post(f"/api/v1/years/{year_id}/statements/build")
    assert built.status_code == 200, built.text
    return year_id, notes
