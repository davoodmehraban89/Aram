"""Stream the 1404 Source sheet's 26-column core with exact XML money.

Cells outside the declared 26-column contract are retained as source metadata;
they are never promoted to another account-detail level or silently dropped.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from posixpath import normpath
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from aram_backend.domain.normalization import normalize_code

SOURCE_HEADERS = (
    "یادداشت کل", "شرح کل", "یادداشت جزء", "جاری / سرمایه ای", "حساب",
    "نوع", "year", "kol", "KOL_NAME", "AccountId", "ACCOUNT_NAME",
    "T1_CODE", "T1_NAME", "T2_CODE", "T2_NAME", "T3_CODE", "T3_NAME",
    "T4_CODE", "T4_NAME", "OPENING", "Debit", "Credit", "PERIODTURNOVER",
    "CLOSING", "طبقه بندی", "مانده صورت مالی",
)
_MONEY_COLUMNS = (19, 20, 21, 22, 23, 25)
# Code fields only: textual spellings remain untouched, numeric XML is decoded exactly.
_CODE_LENGTHS = {4: 64, 7: 64, 9: 128, 11: 128, 13: 128, 15: 128, 17: 128}
_REQUIRED_MONEY_COLUMNS = frozenset({19, 20, 21, 23})
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_PERSIAN = str.maketrans("يك۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "یک01234567890123456789")


class SourceLayoutError(ValueError):
    """The input cannot be represented by the verified Source layout."""


@dataclass(frozen=True)
class SourceRowIssue:
    column: str
    reason: str


@dataclass(frozen=True)
class SourceExtraCell:
    """A populated cell outside A:Z, preserved without assigning it a meaning."""

    column: str
    value: str | None
    formula: str | None


@dataclass(frozen=True)
class SourceFormulaCell:
    """A formula in a source cell, with its untrusted cached value retained."""

    column: str
    formula: str | None
    cached_value: str | None
    formula_type: str | None = None
    shared_index: str | None = None
    reference: str | None = None


@dataclass(frozen=True)
class SourceRow:
    source_row: int
    year: int | None
    values: tuple[str | None, ...]
    amounts: dict[str, int | None]
    issues: tuple[SourceRowIssue, ...]
    extra_cells: tuple[SourceExtraCell, ...] = ()
    formula_columns: tuple[str, ...] = ()
    formula_cells: tuple[SourceFormulaCell, ...] = ()
    numeric_codes: tuple[tuple[int, str], ...] = ()

    def code(self, index: int) -> str | None:
        """Derived code for matching; values always keeps the original XML spelling."""
        return next(
            (code for column, code in self.numeric_codes if column == index), self.values[index]
        )


def _normalize(value: str | None) -> str:
    return " ".join((value or "").translate(_PERSIAN).split())


def _part_path(target: str) -> str:
    path = normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target)
    if not path.startswith("xl/"):
        raise SourceLayoutError("invalid internal workbook relationship")
    return path


def _parts(archive: ZipFile) -> tuple[str, str | None]:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    mapping = {
        relation.attrib["Id"]: relation
        for relation in relationships
        if relation.attrib.get("TargetMode") != "External"
    }
    sheets = [
        sheet for sheet in workbook.iter(_NS + "sheet")
        if sheet.attrib.get("name") == "Source"
    ]
    if len(sheets) != 1:
        raise SourceLayoutError("workbook must contain exactly one Source sheet")
    relation = mapping.get(sheets[0].attrib.get(_REL, ""))
    if relation is None or not relation.attrib.get("Type", "").endswith("/worksheet"):
        raise SourceLayoutError("Source sheet has no internal worksheet relationship")
    shared = next(
        (
            _part_path(r.attrib["Target"])
            for r in mapping.values()
            if r.attrib.get("Type", "").endswith("/sharedStrings")
        ),
        None,
    )
    return _part_path(relation.attrib["Target"]), shared


def _shared_strings(archive: ZipFile, path: str | None) -> list[str]:
    values: list[str] = []
    if path:
        with archive.open(path) as stream:
            for _, element in ET.iterparse(stream, events=("end",)):
                if element.tag == _NS + "si":
                    values.append(
                        "".join(node.text or "" for node in element.iter(_NS + "t"))
                    )
                    element.clear()
    return values


def _read_cells(
    element: ET.Element, shared: list[str], row_number: int
) -> tuple[
    tuple[str | None, ...],
    tuple[SourceExtraCell, ...],
    tuple[str, ...],
    tuple[SourceFormulaCell, ...],
    tuple[str, ...],
    tuple[int, ...],
]:
    values: list[str | None] = [None] * len(SOURCE_HEADERS)
    extra_cells: list[SourceExtraCell] = []
    formula_columns: list[str] = []
    formula_cells: list[SourceFormulaCell] = []
    boolean_columns: list[str] = []
    numeric_code_columns: list[int] = []
    used: set[int] = set()
    for cell in element.findall(_NS + "c"):
        ref = cell.attrib.get("r", "")
        letters = ref.rstrip("0123456789")
        if not letters or not all("A" <= char <= "Z" for char in letters):
            raise SourceLayoutError(f"Source row {row_number}: invalid cell reference")
        if ref[len(letters):] != str(row_number):
            raise SourceLayoutError(f"Source!{ref}: inconsistent physical row identity")
        number = 0
        for char in letters:
            number = 26 * number + ord(char) - ord("A") + 1
        index = number - 1
        if index in used:
            raise SourceLayoutError(f"Source!{ref}: duplicate physical cell")
        used.add(index)

        formula_element = cell.find(_NS + "f")
        has_formula = formula_element is not None
        formula = formula_element.text if has_formula else None
        raw = cell.findtext(_NS + "v")
        kind = cell.attrib.get("t", "n")
        if kind == "b":
            boolean_columns.append(letters)
        if kind == "s" and raw is not None:
            shared_index = int(raw)
            if not 0 <= shared_index < len(shared):
                raise SourceLayoutError(f"Source!{ref}: invalid shared-string index")
            raw = shared[shared_index]
        elif kind == "inlineStr":
            raw = "".join(t.text or "" for t in cell.iter(_NS + "t"))

        if index >= len(values):
            if (raw is not None and raw != "") or has_formula:
                extra_cells.append(SourceExtraCell(letters, raw, formula))
            continue
        if has_formula:
            formula_columns.append(letters)
            formula_cells.append(
                SourceFormulaCell(
                    letters,
                    formula,
                    raw,
                    formula_element.attrib.get("t"),
                    formula_element.attrib.get("si"),
                    formula_element.attrib.get("ref"),
                )
            )
            values[index] = "#FORMULA"
        else:
            values[index] = raw
            if kind == "n" and index in _CODE_LENGTHS and raw not in (None, ""):
                numeric_code_columns.append(index)
    return (
        tuple(values),
        tuple(extra_cells),
        tuple(formula_columns),
        tuple(formula_cells),
        tuple(boolean_columns),
        tuple(numeric_code_columns),
    )


def _integer(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    decimal = Decimal(_normalize(value))
    if not decimal.is_finite() or decimal != decimal.to_integral_value():
        raise ValueError("non-integral amount")
    if not -(2**63) <= decimal <= 2**63 - 1:
        raise ValueError("signed 64-bit rial range exceeded")
    return int(decimal)


def _data_row(
    number: int,
    values: tuple[str | None, ...],
    current_year: int,
    *,
    extra_cells: tuple[SourceExtraCell, ...] = (),
    formula_columns: tuple[str, ...] = (),
    formula_cells: tuple[SourceFormulaCell, ...] = (),
    boolean_columns: tuple[str, ...] = (),
    numeric_code_columns: tuple[int, ...] = (),
) -> SourceRow:
    issues: list[SourceRowIssue] = []
    amounts: dict[str, int | None] = {}
    numeric_codes: list[tuple[int, str]] = []
    for index in numeric_code_columns:
        column = chr(ord("A") + index)
        try:
            numeric = Decimal(values[index] or "")
            limit = _CODE_LENGTHS[index]
            # Bound exponent expansion before converting Decimal to an integer.
            if not numeric.is_finite() or (not numeric.is_zero() and numeric.adjusted() >= limit):
                raise ValueError("invalid numeric code")
            code = normalize_code(numeric, row=number, field=column)
            if len(code) > limit:
                raise ValueError("numeric code exceeds field width")
            numeric_codes.append((index, code))
        except (InvalidOperation, ValueError):
            issues.append(SourceRowIssue(column, "invalid exact integer code"))
    money_columns = {chr(ord("A") + index) for index in _MONEY_COLUMNS}
    core_columns = {chr(ord("A") + index) for index in range(len(SOURCE_HEADERS))}
    for column in boolean_columns:
        if column in core_columns and column not in money_columns:
            issues.append(SourceRowIssue(column, "boolean cell is not a valid source value"))
    for index in (4, 5, 7, 10):
        identity = _normalize(values[index])
        if not identity or identity.startswith("#"):
            issues.append(
                SourceRowIssue(chr(ord("A") + index), "invalid or absent identity")
            )
    try:
        year = _integer(values[6])
        if year not in {current_year - 1, current_year}:
            raise ValueError("unexpected period")
    except (InvalidOperation, ValueError):
        year = None
        issues.append(SourceRowIssue("G", "year is absent or not current/comparative"))
    for index in _MONEY_COLUMNS:
        column = chr(ord("A") + index)
        if column == "Z" and column in formula_columns:
            # Z is the supplementary statement-balance formula in the canonical
            # workbook. Preserve its formula and cache, but never trust the cache
            # as a numeric input to the financial ledger.
            amounts[SOURCE_HEADERS[index]] = None
            continue
        if column in boolean_columns:
            amounts[SOURCE_HEADERS[index]] = None
            issues.append(
                SourceRowIssue(column, "boolean cell is not a valid exact rial amount")
            )
            continue
        try:
            amounts[SOURCE_HEADERS[index]] = _integer(values[index])
        except (InvalidOperation, ValueError):
            amounts[SOURCE_HEADERS[index]] = None
            issues.append(SourceRowIssue(column, "invalid exact rial amount"))
        if (
            index in _REQUIRED_MONEY_COLUMNS
            and amounts[SOURCE_HEADERS[index]] is None
            and not (values[index] or "").strip()
        ):
            issues.append(
                SourceRowIssue(
                    column,
                    "required exact rial amount is blank; zero is not inferred",
                )
            )
    for column in formula_columns:
        if column != "Z":
            issues.append(
                SourceRowIssue(column, "formula cells are not allowed in source rows")
            )
    return SourceRow(
        number,
        year,
        values,
        amounts,
        tuple(issues),
        extra_cells,
        formula_columns,
        formula_cells,
        tuple(numeric_codes),
    )


def iter_source_rows(content: bytes, *, current_year: int) -> Iterator[SourceRow]:
    """Stream every nonempty physical row, including exact coordinates and extras."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 1024 or sum(entry.file_size for entry in entries) > 2 * 1024**3:
                raise SourceLayoutError("workbook exceeds safe archive limits")
            path, strings_path = _parts(archive)
            shared = _shared_strings(archive, strings_path)
            previous = 0
            header_seen = False
            with archive.open(path) as stream:
                for _, element in ET.iterparse(stream, events=("end",)):
                    if element.tag != _NS + "row":
                        continue
                    number = int(element.attrib["r"])
                    if number <= previous:
                        raise SourceLayoutError(
                            "Source physical row order is not strictly increasing"
                        )
                    previous = number
                    if number >= 2:
                        (
                            values,
                            extra_cells,
                            formula_columns,
                            formula_cells,
                            boolean_columns,
                            numeric_code_columns,
                        ) = _read_cells(element, shared, number)
                        if number == 2:
                            for index, expected in enumerate(SOURCE_HEADERS):
                                if _normalize(values[index]) != _normalize(expected):
                                    column = chr(ord("A") + index)
                                    raise SourceLayoutError(
                                        f"Source!{column}2: expected {expected}"
                                    )
                            if extra_cells:
                                raise SourceLayoutError(
                                    f"Source!{extra_cells[0].column}2: "
                                    "unexpected header outside the 26-column contract"
                                )
                            if formula_columns:
                                raise SourceLayoutError(
                                    f"Source!{formula_columns[0]}2: formula in source header"
                                )
                            header_seen = True
                        else:
                            if not header_seen:
                                raise SourceLayoutError("Source header row 2 is missing")
                            if (
                                any(value is not None and value != "" for value in values)
                                or extra_cells
                                or formula_columns
                            ):
                                yield _data_row(
                                    number,
                                    values,
                                    current_year,
                                    extra_cells=extra_cells,
                                    formula_columns=formula_columns,
                                    formula_cells=formula_cells,
                                    boolean_columns=boolean_columns,
                                    numeric_code_columns=numeric_code_columns,
                                )
                    element.clear()
            if not header_seen:
                raise SourceLayoutError("Source header row 2 is missing")
    except (BadZipFile, KeyError, ET.ParseError, IndexError, ValueError) as exc:
        if isinstance(exc, SourceLayoutError):
            raise
        raise SourceLayoutError("invalid XLSX workbook structure") from exc
