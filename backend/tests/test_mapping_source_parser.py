from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest

HEADERS = (
    "کد حساب", "T1_CODE", "جاری / سرمایه ای", "T4_CODE", "T4_NAME", "نوع",
    "کد يادداشت", "شرح يادداشت", "شرح يادداشت فرعی", "فرمول جاری عمرانی",
    "فرمول یادداشت اصلی", "فرمول یادداشت فرعی",
) + tuple(f"unused_{index}" for index in range(6))


def workbook_bytes(*rows: tuple[object, ...]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def valid_row(**overrides: object) -> tuple[object, ...]:
    values: dict[str, object] = {
        "کد حساب": "۰۸۱۶۱",
        "T1_CODE": "001",
        "جاری / سرمایه ای": "جاری",
        "T4_CODE": "004",
        "T4_NAME": "تفصیل چهار",
        "نوع": "oE",
        "کد يادداشت": "۱۰",
        "شرح يادداشت": "عنوان یادداشت",
        "شرح يادداشت فرعی": "شرح فرعی",
        "فرمول جاری عمرانی": "1101O",
        "فرمول یادداشت اصلی": "1101O6",
        "فرمول یادداشت فرعی": "1101O6A",
    }
    values.update(overrides)
    return tuple(values.get(header) for header in HEADERS)


def test_parser_preserves_original_data_sheet_rows_and_text_formula_keys() -> None:
    from aram_backend.mapping_source_parser import parse_mapping_source_1404

    result = parse_mapping_source_1404(workbook_bytes(valid_row()))
    assert result.sheet_name == "Data"
    assert result.source_row_count == 1
    assert result.formula_cell_count == 0
    row = result.rows[0]
    assert row.source_row == 2
    assert row.account_code == "08161"
    assert row.entry_type == "OE"
    assert row.t1_code == "001"
    assert row.t4_code == "004"
    assert row.note_number == "10"
    assert row.formula_keys == ("1101O", "1101O6", "1101O6A")
    assert len(row.raw_values) == 18


def test_parser_rejects_formula_cells_in_formula_key_columns_with_exact_location() -> None:
    from openpyxl import load_workbook

    from aram_backend.mapping_source_parser import (
        MappingSourceParseError,
        parse_mapping_source_1404,
    )

    content = workbook_bytes(valid_row())
    workbook = load_workbook(BytesIO(content))
    workbook["Data"]["J2"] = "=SUM(1,2)"
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()

    with pytest.raises(MappingSourceParseError, match=r"Data!J2"):
        parse_mapping_source_1404(stream.getvalue())


def test_parser_rejects_missing_data_sheet() -> None:
    from openpyxl import Workbook

    from aram_backend.mapping_source_parser import (
        MappingSourceParseError,
        parse_mapping_source_1404,
    )

    workbook = Workbook()
    workbook.active.title = "Mappings"
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()

    with pytest.raises(MappingSourceParseError, match="Data"):
        parse_mapping_source_1404(stream.getvalue())


def test_parser_rejects_a_non_1404_column_layout() -> None:
    from openpyxl import Workbook

    from aram_backend.mapping_source_parser import (
        MappingSourceParseError,
        parse_mapping_source_1404,
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append([f"column_{index}" for index in range(17)])
    sheet.append(["value"] * 17)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()

    with pytest.raises(MappingSourceParseError, match="Data!A1"):
        parse_mapping_source_1404(stream.getvalue())


def test_parser_skips_blank_rows_without_changing_physical_source_row() -> None:
    from aram_backend.mapping_source_parser import parse_mapping_source_1404

    result = parse_mapping_source_1404(
        workbook_bytes(tuple([None] * len(HEADERS)), valid_row())
    )
    assert result.source_row_count == 1
    assert result.rows[0].source_row == 3


def test_original_1404_mapping_workbook_has_497_rows_18_columns_and_no_formulas() -> None:
    from aram_backend.mapping_source_parser import parse_mapping_source_1404

    root = Path(__file__).resolve().parents[2]
    content = (root / "data/mappings/mapping_1404.xlsx").read_bytes()
    result = parse_mapping_source_1404(content)
    assert result.sheet_name == "Data"
    assert result.source_row_count == 497
    assert result.source_column_count == 18
    assert result.formula_cell_count == 0


def test_parser_rejects_reordered_mapping_columns_at_exact_header_cell() -> None:
    from openpyxl import load_workbook

    from aram_backend.mapping_source_parser import (
        MappingSourceParseError,
        parse_mapping_source_1404,
    )

    workbook = load_workbook(BytesIO(workbook_bytes(valid_row())))
    sheet = workbook["Data"]
    sheet["B1"].value, sheet["D1"].value = sheet["D1"].value, sheet["B1"].value
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    with pytest.raises(MappingSourceParseError) as error:
        parse_mapping_source_1404(stream.getvalue())
    assert error.value.sheet == "Data"
    assert error.value.row == 1
    assert error.value.column == "B"


def test_original_1404_has_the_documented_order_of_mapping_headers() -> None:
    from aram_backend.mapping_source_parser import parse_mapping_source_1404

    root = Path(__file__).resolve().parents[2]
    result = parse_mapping_source_1404((root / "data/mappings/mapping_1404.xlsx").read_bytes())
    normalize = str.maketrans("يك", "یک")
    assert tuple(
        " ".join((value or "").translate(normalize).split()) for value in result.source_columns[:12]
    ) == tuple(" ".join(header.translate(normalize).split()) for header in HEADERS[:12])


def test_twelve_headers_without_trailing_columns_and_subnote_warning():
    from openpyxl import Workbook

    from aram_backend.mapping_source_parser import parse_mapping_source_1404

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(HEADERS[:12])
    sheet.append(valid_row(**{"شرح یادداشت فرعی": "#N/A"})[:12])
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    parsed = parse_mapping_source_1404(stream.getvalue())
    assert parsed.source_column_count == 12
    assert parsed.rows[0].subnote_title == "#N/A"
    assert [(issue.row, issue.column, issue.blocking) for issue in parsed.issues] == [(2, "I", False)]


def test_reordered_formula_headers_are_rejected():
    from openpyxl import load_workbook

    from aram_backend.mapping_source_parser import (
        MappingSourceParseError,
        parse_mapping_source_1404,
    )

    workbook = load_workbook(BytesIO(workbook_bytes(valid_row())))
    sheet = workbook["Data"]
    sheet["J1"].value, sheet["K1"].value = sheet["K1"].value, sheet["J1"].value
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    with pytest.raises(MappingSourceParseError, match="Data!J1"):
        parse_mapping_source_1404(stream.getvalue())
