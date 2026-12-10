"""IO groundwork; actual HTTP/auth/browser workflow remains the next step."""

import pytest
from sqlalchemy.orm import Session

from aram_backend.models import FiscalYear
from aram_backend.services.source_store import SourceStore
from aram_backend.services.workspace_import import WorkbookImportError
from aram_backend.services.workspace_io import confirm_selected_workbook, preview_workbook
from test_workspace_editing import _graph_year
from test_workspace_identity import identity_engine as identity_engine
from test_workspace_import import _additions, _database_snapshot, _wire


def test_preview_is_read_only_and_hash_binds_confirm(identity_engine, tmp_path):
    engine = identity_engine
    year, _, before = _graph_year(engine)
    content = _wire(engine, year, before, _additions())
    with Session(engine) as session:
        company = session.get(FiscalYear, year).company_id
    initial = _database_snapshot(engine)
    result = preview_workbook(engine, company_id=company, year_id=year, content=content)
    assert result["can_confirm"]
    assert result["counts"]["formula_rows"] == 4
    assert _database_snapshot(engine) == initial
    with pytest.raises(WorkbookImportError, match="changed since preview"):
        confirm_selected_workbook(
            engine,
            company_id=company,
            year_id=year,
            content=content,
            expected_sha256="0" * 64,
            actor="synthetic-server-actor",
            request_key="hash-test",
            store=SourceStore(tmp_path / "store"),
        )
    assert _database_snapshot(engine) == initial
    receipt = confirm_selected_workbook(
        engine,
        company_id=company,
        year_id=year,
        content=content,
        expected_sha256=result["sha256"],
        actor="synthetic-server-actor",
        request_key="hash-test",
        store=SourceStore(tmp_path / "store"),
    )
    assert receipt["revision"] == 2


def test_wrong_scope_preview_has_structured_error_and_no_writes(identity_engine):
    engine = identity_engine
    year, _, before = _graph_year(engine)
    content = _wire(engine, year, before)
    with Session(engine) as session:
        company = session.get(FiscalYear, year).company_id
    initial = _database_snapshot(engine)
    result = preview_workbook(engine, company_id=company + 1, year_id=year, content=content)
    assert not result["can_confirm"]
    assert result["errors"][0]["sheet"] == "Period"
    assert result["errors"][0]["message_fa"]
    assert _database_snapshot(engine) == initial


@pytest.mark.parametrize("include_ledger", [False, True])
def test_current_export_reopens_and_previews_without_mutation(identity_engine, include_ledger):
    from aram_backend.services.workspace_io import export_workbook
    from aram_backend.services.workspace_workbook import read_workbook

    engine = identity_engine
    year, _, _ = _graph_year(engine)
    with Session(engine) as session:
        company = session.get(FiscalYear, year).company_id
    initial = _database_snapshot(engine)
    content = export_workbook(
        engine, company_id=company, year_id=year, include_ledger=include_ledger
    )
    wire = read_workbook(content)
    assert not wire.errors
    assert bool(wire.rows("Ledger")) == include_ledger
    assert wire.rows("Period")[0]["ledger_mode"] == ("replace" if include_ledger else "keep")
    assert all(row["op"] == "keep" for row in wire.rows("Notes"))
    assert preview_workbook(engine, company_id=company, year_id=year, content=content)[
        "can_confirm"
    ]
    assert _database_snapshot(engine) == initial


def test_synthetic_only_empty_period_and_blank_is_no_write(identity_engine):
    from aram_backend.models import Company
    from aram_backend.services.workspace_identity import capture
    from aram_backend.services.workspace_io import export_workbook

    engine = identity_engine
    with Session(engine) as session:
        company = Company(code="SYNTHETIC-IO", name="Synthetic only")
        session.add(company)
        session.flush()
        year = FiscalYear(company_id=company.id, year=1404)
        session.add(year)
        session.commit()
        company_id, year_id = company.id, year.id
    capture(engine, year_id)
    initial = _database_snapshot(engine)
    for kind in ("blank", "synthetic"):
        content = export_workbook(engine, company_id=company_id, year_id=year_id, kind=kind)
        assert preview_workbook(engine, company_id=company_id, year_id=year_id, content=content)[
            "can_confirm"
        ]
    assert _database_snapshot(engine) == initial


@pytest.mark.parametrize("include_ledger", [False, True])
def test_current_export_of_imported_child_and_raw_ledger_preserves_binding(
    identity_engine, tmp_path, include_ledger
):
    from aram_backend.services.workspace_io import export_workbook
    from test_workspace_import import _confirm

    engine = identity_engine
    year, eight, before = _graph_year(engine)
    sheets = _additions()
    root = before["document"]["identities"][f"legacy-note:{eight}"]
    sheets["Notes"].append(
        dict(
            op="add",
            note_id=root,
            subnote_id="temp:child",
            position="0",
            subnote_number="1",
            subnote_title="Synthetic child",
            statement="BS",
            section="Assets",
        )
    )
    sheets["FormulaRows"].append(
        dict(
            op="add",
            row_id="temp:child-row",
            note_id=root,
            subnote_id="temp:child",
            row_order="0",
            label="Reference",
            formula_logic='note("8",0)',
        )
    )
    sheets["Ledger"] = [
        dict(
            account_code="148348",
            general_code="14",
            subsidiary_code="8348",
            fiscal_year="1404",
            opening="0",
            debit="9007199254740993",
            credit="0",
            closing="9007199254740993",
            detail2_code="0007",
        )
    ]
    imported = _confirm(
        engine,
        year,
        _wire(engine, year, before, sheets, ledger_mode="replace"),
        SourceStore(tmp_path / "store"),
    )
    with Session(engine) as session:
        company = session.get(FiscalYear, year).company_id
    content = export_workbook(
        engine, company_id=company, year_id=year, include_ledger=include_ledger
    )
    preview = preview_workbook(engine, company_id=company, year_id=year, content=content)
    assert preview["can_confirm"], preview
    confirmed = _confirm(engine, year, content, SourceStore(tmp_path / "store"), key="roundtrip")
    original = imported["document"]["workbook"]
    result = confirmed["document"]["workbook"]
    assert result["notes"] == original["notes"]
    assert result["rows"] == original["rows"]
    assert result["mappings"] == original["mappings"]
    assert result["ledger"][0]["t2_code"] == "0007"
