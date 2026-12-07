"""Tax forensic tool: independent synthetic inputs, including refusal paths."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def audit(tmp_path):
    namespace = runpy.run_path(str(ROOT / "tools/audit_tax_grid.py"))
    main = namespace["main"]
    main.__globals__["ROOT"] = tmp_path
    official = tmp_path / "data/official_statements/financial_1404.xlsx"
    ledger = tmp_path / "data/source_ledgers/source_1404.xlsx"
    truth = tmp_path / "tests/golden/official_1404.json"
    for path in (official, ledger, truth):
        path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = "28"
    sheet["Q44"] = 2
    sheet["S44"] = 1
    sheet["B38"] = 1399
    sheet["E38"] = 123
    sheet.row_dimensions[38].hidden = True
    wb.save(official)
    wb.close()
    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.append([None] * 26)
    sheet.append([f"header{i}" for i in range(26)])
    for year, note, balance in (
        (1403, 21, -1_000_000),
        (1404, 21, -1_500_000),
        (1404, 13, 9_000_000),
        (1402, 21, -100_000_000),
    ):
        row = [None] * 26
        row[0], row[2], row[6], row[9] = note, "ماليات پرداختني", year, 388519
        row[25] = balance
        sheet.append(row)
    wb.save(ledger)
    wb.close()
    truth.write_text(
        json.dumps(
            {
                "note_cells": [
                    {"sheet": "28", "row": r, "col": c, "value": value, "cell": f"28!R{r}C{c}"}
                    for r, c, value in ((38, 5, 123), (44, 17, 2), (44, 19, 1))
                ]
            }
        )
    )
    return main, official, ledger, truth


def test_report_filters_year_and_note_and_preserves_inputs(audit, capsys):
    main, *paths = audit
    before = [path.read_bytes() for path in paths]
    main()
    report = capsys.readouterr().out
    assert "Scope: **3**" in report
    assert "| E38 | 1399 | True | declared profit/loss | 123 |" in report
    assert "| Q44 |  | False | current payable | 2 | ledger note 21, 1404" in report
    assert "| S44 |  | False | comparative payable | 1 | ledger note 21, 1403" in report
    assert "| 1404 | 13 |" in report
    assert "| 1402 |" not in report
    assert [path.read_bytes() for path in paths] == before


def test_golden_disagreement_is_refused(audit):
    main, _, _, truth = audit
    payload = json.loads(truth.read_text())
    payload["note_cells"][0]["value"] = 124
    truth.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="Golden/workbook disagreement"):
        main()


def test_missing_source_is_not_interpreted_as_zero(audit):
    main, _, ledger, truth = audit
    wb = openpyxl.load_workbook(ledger)
    wb.active.delete_rows(4)
    wb.save(ledger)
    wb.close()
    # A printed zero must not let a missing source group pass reconciliation.
    official = audit[1]
    wb = openpyxl.load_workbook(official)
    wb.active["Q44"] = 0
    wb.save(official)
    wb.close()
    payload = json.loads(truth.read_text())
    payload["note_cells"][1]["value"] = 0
    truth.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="Missing note 21 source balance for 1404"):
        main()


def test_nonintegral_source_is_refused(audit):
    main, _, ledger, _ = audit
    wb = openpyxl.load_workbook(ledger)
    wb.active.cell(4, 26, -1_500_000.25)
    wb.save(ledger)
    wb.close()
    with pytest.raises(ValueError, match="Non-integral source amount"):
        main()
