"""WIN2-04A independent wire contracts, no importer/financial activation claim."""

from io import BytesIO

import pytest
from openpyxl import load_workbook

from aram_backend.services.workspace_workbook import HEADERS, SHEETS, read_workbook, write_workbook


@pytest.fixture
def period():
    return {
        "contract_version": "1.0",
        "export_kind": "current",
        "company_id": "7",
        "year_id": "9",
        "fiscal_year": "1404",
        "base_revision": "3",
        "base_digest": "a" * 64,
        "source_fingerprint": "b" * 64,
        "ledger_mode": "keep",
        "file_id": "00000000-0000-4000-8000-000000000001",
        "numbering_policy": "preserve",
    }


def mutate(content, edit):
    workbook = load_workbook(BytesIO(content))
    edit(workbook)
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def test_blank_template_six_sheets_exact_text_roundtrip(period):
    content = write_workbook(period)
    workbook = load_workbook(BytesIO(content))
    assert tuple(workbook.sheetnames) == SHEETS
    for name, headers in HEADERS.items():
        assert tuple(c.value for c in workbook[name][1]) == headers
    assert all(sheet.sheet_view.rightToLeft for sheet in workbook)
    assert all(c.number_format == "@" for c in workbook["Period"][2])
    workbook.close()
    result = read_workbook(content)
    assert result.errors == ()
    assert result.rows("Period") == (period,)
    assert result.rows("Ledger") == ()


def test_large_rial_leading_zero_and_missing_vs_zero_roundtrip(period):
    period["ledger_mode"] = "replace"
    ledger = {
        "account_code": "000123",
        "general_code": "001",
        "account_name": "Synthetic test only",
        "fiscal_year": "1404",
        "opening": "9007199254740998",
        "debit": "0",
        "credit": "0",
        "closing": "9007199254740998",
        "statement_balance": "",
        "detail2_code": "0009",
    }
    result = read_workbook(write_workbook(period, {"Ledger": (ledger,)}))
    assert result.errors == ()
    row = result.rows("Ledger")[0]
    for name, value in ledger.items():
        assert row[name] == value
    assert row["debit"] == "0" and row["statement_balance"] == ""


def test_late_bad_money_has_exact_sheet_row_column(period):
    period["ledger_mode"] = "replace"
    first = {"account_code": "0001", "fiscal_year": "1404", "closing": "9007199254740998"}
    last = {**first, "account_code": "0002", "closing": "9.2e18"}
    result = read_workbook(write_workbook(period, {"Ledger": (first, last)}))
    error = next(e for e in result.errors if e.code == "integer_rial")
    assert (error.sheet, error.row, error.column) == ("Ledger", 3, "closing")
    assert error.message_fa
    # Parser retains diagnostics; it neither partially imports nor owns any DB.
    assert result.rows("Ledger")[0]["closing"] == "9007199254740998"


@pytest.mark.parametrize("value", [9007199254740998, 3.0, "=1+1"])
def test_numeric_or_formula_cell_is_refused_not_coerced(period, value):
    period["ledger_mode"] = "replace"
    content = write_workbook(
        period, {"Ledger": ({"account_code": "0001", "fiscal_year": "1404", "closing": "0"},)}
    )
    content = mutate(
        content,
        lambda w: setattr(
            w["Ledger"].cell(row=2, column=HEADERS["Ledger"].index("closing") + 1), "value", value
        ),
    )
    result = read_workbook(content)
    assert any(
        e.column == "closing" and e.code in {"text_required", "excel_formula"}
        for e in result.errors
    )


def test_formula_rows_plain_logic_and_untrusted_metadata_preserved(period):
    formula = {
        "op": "update",
        "row_id": "persisted-row",
        "expected_revision": "3",
        "note_id": "persisted-root",
        "subnote_id": "persisted-child",
        "row_order": "0",
        "label": "Synthetic",
        "formula_logic": 'note("8",0)+1',
        "bindings_json": '{"untrusted":"must validate against server"}',
    }
    result = read_workbook(write_workbook(period, {"FormulaRows": (formula,)}))
    assert not result.errors
    assert result.rows("FormulaRows") == (formula,)


@pytest.mark.parametrize(
    "mode,rows,code",
    [("replace", (), "empty_replace"), ("keep", ({"fiscal_year": "1404"},), "keep_with_rows")],
)
def test_ledger_mode_never_silently_replaces_or_ignores(period, mode, rows, code):
    period["ledger_mode"] = mode
    result = read_workbook(write_workbook(period, {"Ledger": rows}))
    assert code in {e.code for e in result.errors}


def test_unknown_version_and_wrong_ledger_year_are_precise(period):
    period.update(contract_version="2.0", ledger_mode="replace")
    result = read_workbook(write_workbook(period, {"Ledger": ({"fiscal_year": "1403"},)}))
    assert {e.code for e in result.errors} == {"version", "wrong_year"}


def test_explicit_deletion_and_duplicate_operation_rejected(period):
    note = {"op": "delete", "note_id": "stable-root", "expected_revision": "3"}
    assert not read_workbook(write_workbook(period, {"Notes": (note,)})).errors
    duplicate = read_workbook(write_workbook(period, {"Notes": (note, note)}))
    assert any(e.code == "identity" and e.row == 3 for e in duplicate.errors)
    missing = read_workbook(
        write_workbook(period, {"Notes": ({"op": "delete", "expected_revision": "3"},)})
    )
    assert any(e.code == "identity" for e in missing.errors)
    # Omission remains a genuinely empty operation list, never a deletion plan.
    assert read_workbook(write_workbook(period)).rows("Notes") == ()


def test_root_and_subnote_metadata_are_separate_and_lossless(period):
    root = {
        "op": "keep",
        "note_id": "root",
        "expected_revision": "3",
        "statement": "BS",
        "section": "Assets",
        "note_number": "7-1",
        "note_title": "Literal root",
        "configuration_patch_json": '{"unknown":{"preserve":null}}',
    }
    child = {
        **root,
        "op": "add",
        "subnote_id": "temp:child",
        "subnote_number": "01",
        "subnote_title": "Synthetic child",
        "expected_revision": "",
    }
    result = read_workbook(write_workbook(period, {"Notes": (root, child)}))
    assert not result.errors
    assert result.rows("Notes")[1]["note_number"] == "7-1"
    assert result.rows("Notes")[1]["subnote_number"] == "01"
    assert result.rows("Notes")[0]["configuration_patch_json"] == root["configuration_patch_json"]


@pytest.mark.parametrize("sheet", list(HEADERS))
def test_duplicate_or_unknown_header_is_not_accepted(period, sheet):
    content = mutate(
        write_workbook(period), lambda w: setattr(w[sheet]["B1"], "value", w[sheet]["A1"].value)
    )
    assert any(e.code == "headers" and e.sheet == sheet for e in read_workbook(content).errors)


def test_missing_sheet_bad_archive_and_nontext_writer(period):
    content = mutate(write_workbook(period), lambda w: w.remove(w["FormulaRows"]))
    assert any(e.code == "sheets" for e in read_workbook(content).errors)
    assert read_workbook(b"not an xlsx").errors[0].code == "invalid_xlsx"
    with pytest.raises(ValueError, match="exact text"):
        write_workbook({**period, "base_revision": 3})


@pytest.mark.parametrize(
    "column,value,code",
    [
        ("company_id", "", "period_identity"),
        ("year_id", "0", "period_identity"),
        ("base_revision", "-1", "base_revision"),
        ("base_digest", "invalid", "base_digest"),
        ("source_fingerprint", "", "fingerprint"),
        ("file_id", "invalid", "file_id"),
        ("numbering_policy", "", "numbering_policy"),
    ],
)
def test_period_metadata_is_explicit_not_defaulted(period, column, value, code):
    period[column] = value
    result = read_workbook(write_workbook(period))
    assert any(
        e.sheet == "Period" and e.row == 2 and e.column == column and e.code == code
        for e in result.errors
    )


def test_macro_external_link_and_expansion_budget_refused(period, monkeypatch):
    from zipfile import ZIP_DEFLATED, ZipFile

    from aram_backend.services import workspace_workbook

    original = write_workbook(period)
    for extra in ("xl/vbaProject.bin", "xl/externalLinks/externalLink1.xml"):
        content = BytesIO(original)
        with ZipFile(content, "a", ZIP_DEFLATED) as archive:
            archive.writestr(extra, b"synthetic active content")
        assert read_workbook(content.getvalue()).errors[0].code == "invalid_xlsx"
    monkeypatch.setattr(workspace_workbook, "MAX_EXPANDED", 1)
    assert read_workbook(original).errors[0].code == "invalid_xlsx"


def test_truncated_sheet_xml_returns_diagnostics_not_exception(period):
    from zipfile import ZipFile

    output = BytesIO()
    with ZipFile(BytesIO(write_workbook(period))) as original, ZipFile(output, "w") as changed:
        for entry in original.infolist():
            content = original.read(entry.filename)
            if entry.filename == "xl/worksheets/sheet2.xml":
                content = b"<worksheet><unclosed"
            changed.writestr(entry.filename, content)
    assert read_workbook(output.getvalue()).errors[0].code == "invalid_xlsx"


def rewrite_zip(content, changes):
    from zipfile import ZipFile

    output = BytesIO()
    with ZipFile(BytesIO(content)) as original, ZipFile(output, "w") as changed:
        for entry in original.infolist():
            changed.writestr(
                entry.filename, changes.get(entry.filename, original.read(entry.filename))
            )
    return output.getvalue()


def test_forged_small_dimensions_do_not_hide_late_operation(period):
    content = write_workbook(
        period, {"Notes": ({"op": "delete", "note_id": "retained-id", "expected_revision": "3"},)}
    )
    from zipfile import ZipFile

    with ZipFile(BytesIO(content)) as original:
        name = "xl/worksheets/sheet4.xml"
        xml = original.read(name)
    import re

    xml = re.sub(rb'<dimension ref="[^"]+"/>', b'<dimension ref="A1:A1"/>', xml)
    result = read_workbook(rewrite_zip(content, {name: xml}))
    assert not result.errors
    assert result.rows("Notes")[0]["note_id"] == "retained-id"


def test_external_relationships_and_xml_entities_are_refused(period):
    content = write_workbook(period)
    for xml in (
        b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId9" Type="synthetic" Target="https://example.invalid" TargetMode="External"/></Relationships>',
        b'<!DOCTYPE a [<!ENTITY x "synthetic">]><a>&x;</a>',
    ):
        hostile = rewrite_zip(content, {"_rels/.rels": xml})
        assert read_workbook(hostile).errors[0].code == "invalid_xlsx"


@pytest.mark.parametrize("kind", ["blank", "synthetic", "current"])
def test_export_kind_is_retained_as_metadata(period, kind):
    period["export_kind"] = kind
    result = read_workbook(write_workbook(period))
    assert not result.errors
    assert result.rows("Period")[0]["export_kind"] == kind


def test_wrong_year_after_blank_row_keeps_original_coordinate(period):
    period["ledger_mode"] = "replace"
    content = write_workbook(
        period,
        {
            "Ledger": (
                {"account_code": "001", "fiscal_year": "1404"},
                {"account_code": "002", "fiscal_year": "1403"},
            )
        },
    )
    content = mutate(content, lambda workbook: workbook["Ledger"].insert_rows(3))
    result = read_workbook(content)
    assert any(
        e.sheet == "Ledger" and e.row == 4 and e.column == "fiscal_year" and e.code == "wrong_year"
        for e in result.errors
    )
    assert dict(result.locations)["Ledger"] == (2, 4)


def test_temporary_identity_is_file_scoped_and_mapping_move_is_not_an_operation(period):
    note = {"op": "add", "note_id": "temp:shared"}
    mapping = {"op": "add", "mapping_id": "temp:shared", "note_id": "temp:shared"}
    result = read_workbook(write_workbook(period, {"Notes": (note,), "Mappings": (mapping,)}))
    assert any(e.sheet == "Mappings" and e.code == "temporary_duplicate" for e in result.errors)
    moved = {**mapping, "op": "move", "mapping_id": "retained", "expected_revision": "3"}
    result = read_workbook(write_workbook(period, {"Mappings": (moved,)}))
    assert any(e.sheet == "Mappings" and e.code == "operation" for e in result.errors)


@pytest.mark.parametrize("value", ["[]", '{"x":NaN}', "{invalid"])
def test_configuration_json_is_an_object_and_never_nonfinite(period, value):
    note = {
        "op": "update",
        "note_id": "retained",
        "expected_revision": "3",
        "configuration_patch_json": value,
    }
    result = read_workbook(write_workbook(period, {"Notes": (note,)}))
    assert any(
        e.sheet == "Notes" and e.column == "configuration_patch_json" and e.code == "json_object"
        for e in result.errors
    )


def test_machine_contract_matches_runtime_wire_headers():
    import json
    from pathlib import Path

    from aram_backend.services.workspace_workbook import (
        MAX_BYTES,
        MAX_EXPANDED,
        MAX_ROWS,
        OPERATIONS,
        VERSION,
    )

    contract = json.loads(
        (Path(__file__).resolve().parents[2] / "docs/contracts/workspace_excel_v1.json").read_text()
    )
    assert contract["limits"] == {
        "compressed_bytes": MAX_BYTES,
        "expanded_bytes": MAX_EXPANDED,
        "max_data_rows_per_sheet": MAX_ROWS,
    }
    assert contract["contract_version"] == VERSION
    assert tuple(contract["sheet_order"]) == SHEETS
    for name, headers in HEADERS.items():
        assert tuple(c["name"] for c in contract["sheets"][name]["columns"]) == headers
        assert all(c["wire_type"] == "text" for c in contract["sheets"][name]["columns"])
        if name in OPERATIONS:
            assert set(contract["sheets"][name]["operations"]) == OPERATIONS[name]


def test_writer_does_not_silently_drop_unknown_sheet_or_column(period):
    with pytest.raises(ValueError, match="unknown data sheet"):
        write_workbook(period, {"Unknown": ({"value": "synthetic"},)})
    with pytest.raises(ValueError, match="unknown Notes columns"):
        write_workbook(period, {"Notes": ({"unknown": "synthetic"},)})


@pytest.mark.parametrize(
    "sheet,column",
    [
        ("Period", "source_fingerprint"),
        ("Notes", "note_title"),
        ("Notes", "configuration_patch_json"),
    ],
)
def test_writer_rejects_overlong_text_before_excel_can_truncate(period, sheet, column):
    value = "x" * 32768
    if column == "configuration_patch_json":
        value = '{"text":"' + value + '"}'
    if sheet == "Period":
        period[column] = value
        rows = None
    else:
        rows = {sheet: ({column: value},)}
    with pytest.raises(ValueError, match="cell text exceeds Excel limit"):
        write_workbook(period, rows)


def test_writer_preserves_maximum_excel_text_exactly(period):
    value = "م" * 32767
    content = write_workbook(
        period, {"Notes": ({"op": "add", "note_id": "temp:long", "note_title": value},)}
    )
    result = read_workbook(content)
    assert result.rows("Notes")[0]["note_title"] == value
