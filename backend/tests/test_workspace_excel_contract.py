"""Check the proposed review contract, not an implemented Excel import."""

import json
from pathlib import Path


def test_v1_contract_has_period_identity_operation_and_precise_diagnostics():
    contract = json.loads(
        (Path(__file__).resolve().parents[2] / "docs/contracts/workspace_excel_v1.json").read_text()
    )
    assert contract["version"] == 1 and contract["contract"] == "aram.workspace"
    assert contract["status"].startswith("proposed-")
    sheets = contract["sheets"]
    assert set(sheets) == {"Guide", "Period", "Ledger", "Notes", "Mappings", "FormulaRows"}
    assert {
        "company_id",
        "year_id",
        "fiscal_year",
        "base_revision",
        "file_id",
        "ledger_mode",
    } <= set(sheets["Period"])
    assert {
        "statement",
        "section",
        "note_number",
        "note_title",
        "subnote_number",
        "subnote_title",
    } <= set(sheets["Notes"])
    assert set(contract["operations"]) == {"add", "update", "move", "delete", "keep"}
    assert set(contract["numbering_policies"]) == {"preserve", "renumber"}
    assert set(contract["ledger_modes"]) == {"keep", "replace"}
    assert {"sheet", "row", "column", "code", "message_fa"} == set(contract["diagnostic_fields"])
    for sheet in ("Notes", "Mappings", "FormulaRows"):
        assert {"operation", "identity", "expected_revision"} <= set(sheets[sheet])
        assert len(sheets[sheet]) == len(set(sheets[sheet]))
    assert {"note_identity", "subnote_identity"} <= set(sheets["Mappings"])
    assert "bindings_json" in sheets["FormulaRows"]
