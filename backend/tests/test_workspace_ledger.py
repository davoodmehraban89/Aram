"""Synthetic wire-to-ledger semantic tests; no database/apply acceptance."""

from dataclasses import replace
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

from aram_backend.domain.hierarchy import canonical_full_code, ledger_to_pilot
from aram_backend.services.workspace_ledger import validate_ledger
from aram_backend.services.workspace_workbook import write_workbook


@pytest.fixture
def period():
    return dict(
        contract_version="1.0",
        export_kind="synthetic",
        company_id="7",
        year_id="9",
        fiscal_year="1404",
        base_revision="3",
        base_digest="a" * 64,
        source_fingerprint="b" * 64,
        ledger_mode="replace",
        file_id="00000000-0000-4000-8000-000000000001",
        numbering_policy="preserve",
    )


@pytest.fixture
def row():
    return dict(
        account_code="0010002",
        general_code="001",
        subsidiary_code="0002",
        account_name="Synthetic only",
        fiscal_year="1404",
        entry_type="raw",
        detail1_code="01",
        detail2_code="002",
        detail3_code="0003",
        detail4_code="00004",
        opening="9007199254740998",
        debit="0",
        credit="-1",
        closing="9007199254740999",
        statement_balance="",
        source_note="007",
        source_detail_note="0008",
    )


def validate(content, **scope):
    return validate_ledger(content, **(dict(company_id=7, year_id=9, fiscal_year=1404) | scope))


def test_exact_record_adapter_uses_subsidiary_not_full_key(period, row):
    result = validate(write_workbook(period, {"Ledger": (row,)}))
    assert not result.errors
    assert result.ledger_mode == "replace"
    (record,) = result.records
    assert record.row_number == 2
    assert record.account_code == "0002"
    assert record.general_code == "001"
    assert record.opening == Decimal("9007199254740998")
    assert record.closing == Decimal("9007199254740999")
    assert record.credit == Decimal(-1)
    assert record.debit == Decimal(0)
    assert record.statement_balance is None
    assert (record.t1_code, record.t2_code, record.t3_code, record.t4_code) == (
        "01",
        "002",
        "0003",
        "00004",
    )
    assert (record.source_note, record.source_detail_note) == ("007", "0008")
    levels = ledger_to_pilot(kol=record.general_code, hesab=record.account_code)
    assert canonical_full_code(levels) == row["account_code"]
    assert record.account_name == row["account_name"]
    assert record.source_year == 1404
    assert record.entry_type == "raw"


@pytest.mark.parametrize("column", ["subsidiary_code", "opening", "debit", "credit", "closing"])
def test_missing_required_value_is_not_zero_and_invalidates_whole_batch(period, row, column):
    bad = row | {column: ""}
    result = validate(write_workbook(period, {"Ledger": (row, bad)}))
    assert result.records == ()
    assert result.ledger_mode is None
    assert any(e.row == 3 and e.column == column and e.code == "required" for e in result.errors)


@pytest.mark.parametrize("scope", [dict(company_id=8), dict(year_id=10), dict(fiscal_year=1403)])
def test_trusted_scope_mismatch_is_not_applicable(period, row, scope):
    result = validate(write_workbook(period, {"Ledger": (row,)}), **scope)
    assert not result.records
    assert any(e.code == "scope" for e in result.errors)


@pytest.mark.parametrize(
    "column,value",
    [("account_code", "0002"), ("account_code", "001000201"), ("general_code", "009")],
)
def test_canonical_account_identity_must_reconcile(period, row, column, value):
    result = validate(write_workbook(period, {"Ledger": (row | {column: value},)}))
    assert not result.records
    assert any(e.code == "account_identity" for e in result.errors)


def test_optional_zero_is_not_missing(period, row):
    missing = validate(write_workbook(period, {"Ledger": (row,)}))
    zero = validate(write_workbook(period, {"Ledger": (row | {"statement_balance": "0"},)}))
    assert missing.records[0].statement_balance is None
    assert zero.records[0].statement_balance == Decimal(0)
    assert replace(missing.records[0], statement_balance=Decimal(0)) == zero.records[0]


def test_keep_does_not_manufacture_replacement(period):
    result = validate(write_workbook(period | {"ledger_mode": "keep"}))
    assert result.records == ()
    assert not result.errors
    assert result.ledger_mode == "keep"


def test_physical_row_after_blank_is_reported(period, row):
    content = write_workbook(period, {"Ledger": (row, row | {"closing": ""})})
    workbook = load_workbook(BytesIO(content))
    workbook["Ledger"].insert_rows(3)
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    result = validate(output.getvalue())
    assert not result.records
    assert any(e.row == 4 and e.column == "closing" for e in result.errors)


@pytest.mark.parametrize("value", ["1.5", "NaN", "=1+1"])
def test_codec_errors_cannot_be_bypassed(period, row, value):
    result = validate(write_workbook(period, {"Ledger": (row | {"debit": value},)}))
    assert result.errors
    assert not result.records
    assert result.ledger_mode is None


def test_no_implicit_normalization_of_source_codes(period, row):
    result = validate(write_workbook(period, {"Ledger": (row | {"detail1_code": " 01 "},)}))
    assert not result.records
    assert any(e.code == "exact_code" and e.column == "detail1_code" for e in result.errors)


@pytest.mark.parametrize("value", [True, 0, -1, "7"])
def test_invalid_trusted_scope_rejected(value):
    with pytest.raises(ValueError, match="trusted scope"):
        validate(b"invalid", company_id=value)
