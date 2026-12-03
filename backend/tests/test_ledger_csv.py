"""D-06 acceptance: CSV ledger support with the same rules as XLSX."""

from __future__ import annotations

import pytest

from aram_backend.ledger_parser import (
    LedgerParseError,
    parse_general_ledger_csv,
    parse_ledger,
)

HEADER = [
    "حساب",
    "kol",
    "ACCOUNT_NAME",
    "year",
    "نوع",
    "T1_CODE",
    "T2_CODE",
    "T3_CODE",
    "T4_CODE",
    "OPENING",
    "Debit",
    "Credit",
    "CLOSING",
]
ROW = ["0101", "14", "نمونه حساب", "۱۴۰۴", "O", "", "", "", "", "۰", "۱۲۵۰", "۰", "۱۲۵۰"]


def _csv(header, row, sep=",", encoding="utf-8"):
    return (sep.join(header) + "\n" + sep.join(row) + "\n").encode(encoding)


def test_csv_utf8_parses_with_normalization():
    content = _csv(HEADER, ROW)
    records = list(parse_general_ledger_csv(content))
    assert len(records) == 1
    r = records[0]
    assert r.account_code == "0101"
    assert r.source_year == 1404
    assert str(r.debit) == "1250"
    assert r.account_name == "نمونه حساب"


def test_csv_utf8_bom():
    content = b"\xef\xbb\xbf" + _csv(HEADER, ROW)
    assert list(parse_general_ledger_csv(content))[0].account_code == "0101"


def test_csv_windows_1256():
    # cp1256 cannot encode Persian digits; a Windows-1256 export uses ASCII numerals.
    row = ROW.copy()
    row[3] = "1404"
    row[9] = row[11] = row[12] = "0"
    row[10] = "1250"
    content = _csv(HEADER, row, encoding="cp1256")
    assert list(parse_general_ledger_csv(content))[0].debit == 1250


def test_csv_tab_delimiter():
    content = _csv(HEADER, ROW, sep="\t")
    assert list(parse_general_ledger_csv(content))[0].account_code == "0101"


def test_csv_semicolon_delimiter():
    content = _csv(HEADER, ROW, sep=";")
    assert list(parse_general_ledger_csv(content))[0].account_code == "0101"


def test_csv_leading_zeros_preserved():
    row = ROW.copy()
    row[0] = "۰۰۱۲"
    content = _csv(HEADER, row)
    assert list(parse_general_ledger_csv(content))[0].account_code == "0012"


def test_csv_missing_required_header_raises():
    header = [h for h in HEADER if h != "Debit"]
    row = ROW[:5] + ROW[6:]
    content = _csv(header, row)
    with pytest.raises(LedgerParseError, match="missing required headers"):
        list(parse_general_ledger_csv(content))


def test_csv_empty_raises():
    with pytest.raises(LedgerParseError, match="empty"):
        list(parse_general_ledger_csv(b""))


def test_parse_ledger_routes_by_extension():
    content = _csv(HEADER, ROW)
    assert list(parse_ledger(content, "ledger.csv"))[0].account_code == "0101"
    with pytest.raises(LedgerParseError, match="only .xlsx and .csv"):
        list(parse_ledger(content, "ledger.txt"))


def test_csv_streaming_is_iterator():
    content = _csv(HEADER, ROW)
    result = parse_general_ledger_csv(content)
    assert hasattr(result, "__next__")
