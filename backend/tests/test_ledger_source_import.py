from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import Workbook

from aram_backend.source_1404_rows import SOURCE_HEADERS, iter_source_rows
from aram_backend.services.ledger_source_import import (
    LedgerSourceError,
    source_row_to_ledger_record,
)


def source_book(*rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Source"
    sheet.append([None] * 19 + ["=SUM(T3:T4)"])
    sheet.append(SOURCE_HEADERS)
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def source_row(*, year=1404, account="008161", debit="9007199254740993"):
    return (
        "10", "عنوان یادداشت", "شرح فرعی", "جاری", account, "o", year, "07",
        "کل آزمایشی", "001", "حساب آزمایشی", "01", "تفصیل اول", "002",
        "تفصیل دوم", "03", "تفصیل سوم", "004", "تفصیل چهارم", None, debit,
        "3", "9007199254740990", "9007199254740990", "طبقه", "9007199254740990",
    )


def test_source_row_conversion_preserves_four_details_exact_amounts_and_all_26_columns():
    [row] = list(iter_source_rows(source_book(source_row()), current_year=1404))
    record = source_row_to_ledger_record(row)
    assert record.row_number == 3
    assert record.source_year == 1404
    assert record.account_code == "008161"
    assert record.general_code == "07"
    assert record.account_name == "حساب آزمایشی"
    assert (record.t1_code, record.t2_code, record.t3_code, record.t4_code) == (
        "01", "002", "03", "004"
    )
    assert record.cap_class == "جاری"
    assert record.opening == Decimal(0)
    assert record.debit == Decimal("9007199254740993")
    assert record.credit == Decimal(3)
    assert record.period_turnover == Decimal("9007199254740990")
    assert record.closing == Decimal("9007199254740990")
    assert record.statement_balance == Decimal("9007199254740990")
    assert len(record.source_columns) == 26
    assert record.source_columns[1] == "عنوان یادداشت"
    assert record.source_columns[12] == "تفصیل اول"
    assert record.source_columns[24] == "طبقه"
    assert record.t5_code == ""


def test_source_row_conversion_retains_unlabelled_extension_metadata():
    [row] = list(
        iter_source_rows(
            source_book(source_row() + ("unlabelled AA value",)),
            current_year=1404,
        )
    )
    record = source_row_to_ledger_record(row)
    assert record.source_extensions == (("AA", "unlabelled AA value", None),)
    assert len(record.source_columns) == 26


@pytest.mark.parametrize(
    "row_factory",
    [
        lambda: source_row(year=1403),
        lambda: source_row(account=""),
    ],
)
def test_source_row_conversion_refuses_comparative_or_invalid_rows(row_factory):
    [row] = list(iter_source_rows(source_book(row_factory()), current_year=1404))
    with pytest.raises(LedgerSourceError):
        source_row_to_ledger_record(row)
