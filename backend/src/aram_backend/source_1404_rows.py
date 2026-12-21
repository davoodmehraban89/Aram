"""Read the original Source layout, preserving exact XML tokens and row lineage."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from posixpath import normpath
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

SOURCE_HEADERS = (
    "یادداشت کل", "شرح کل", "یادداشت جزء", "جاری / سرمایه ای", "حساب",
    "نوع", "year", "kol", "KOL_NAME", "AccountId", "ACCOUNT_NAME",
    "T1_CODE", "T1_NAME", "T2_CODE", "T2_NAME", "T3_CODE", "T3_NAME",
    "T4_CODE", "T4_NAME", "OPENING", "Debit", "Credit", "PERIODTURNOVER",
    "CLOSING", "طبقه بندی", "مانده صورت مالی",
)
SOURCE_EXTENSION_HEADERS = ("T5_CODE",)
_MONEY_COLUMNS = (19, 20, 21, 22, 23, 25)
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
class SourceRow:
    source_row: int
    year: int | None
    values: tuple[str | None, ...]
    amounts: dict[str, int | None]
    issues: tuple[SourceRowIssue, ...]
    t5_code: str | None = None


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
    sheets = [sheet for sheet in workbook.iter(_NS + "sheet") if sheet.attrib.get("name") == "Source"]
    if len(sheets) != 1:
        raise SourceLayoutError("workbook must contain exactly one Source sheet")
    relation = mapping.get(sheets[0].attrib.get(_REL, ""))
    if relation is None or not relation.attrib.get("Type", "").endswith("/worksheet"):
        raise SourceLayoutError("Source sheet has no internal worksheet relationship")
    shared = next(
        (_part_path(r.attrib["Target"]) for r in mapping.values()
         if r.attrib.get("Type", "").endswith("/sharedStrings")),
        None,
    )
    return _part_path(relation.attrib["Target"]), shared


def _shared_strings(archive: ZipFile, path: str | None) -> list[str]:
    values: list[str] = []
    if path:
        with archive.open(path) as stream:
            for _, element in ET.iterparse(stream, events=("end",)):
                if element.tag == _NS + "si":
                    values.append("".join(node.text or "" for node in element.iter(_NS + "t")))
                    element.clear()
    return values


def _read_cells(
    element: ET.Element, shared: list[str], row_number: int
) -> tuple[tuple[str | None, ...], tuple[str | None, ...]]:
    values: list[str | None] = [None] * len(SOURCE_HEADERS)
    extensions: list[str | None] = [None] * len(SOURCE_EXTENSION_HEADERS)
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
        raw = cell.findtext(_NS + "v")
        kind = cell.attrib.get("t", "n")
        if kind == "s" and raw is not None:
            shared_index = int(raw)
            if not 0 <= shared_index < len(shared):
                raise SourceLayoutError(f"Source!{ref}: invalid shared-string index")
            raw = shared[shared_index]
        elif kind == "inlineStr":
            raw = "".join(t.text or "" for t in cell.iter(_NS + "t"))
        if raw is None and cell.find(_NS + "f") is not None:
            raw = "#NO_CACHED_VALUE"
        if index >= len(values):
            extension_index = index - len(values)
            if extension_index < len(extensions):
                extensions[extension_index] = raw
            elif raw is not None and raw != "":
                raise SourceLayoutError(f"Source!{ref}: unexpected data outside the declared source extensions")
            continue
        values[index] = raw
    return tuple(values), tuple(extensions)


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
    t5_code: str | None = None,
) -> SourceRow:
    issues: list[SourceRowIssue] = []
    amounts: dict[str, int | None] = {}
    for index in (4, 5, 7, 10):
        identity = _normalize(values[index])
        if not identity or identity.startswith("#"):
            issues.append(SourceRowIssue(chr(ord("A") + index), "invalid or absent identity"))
    try:
        year = _integer(values[6])
        if year not in {current_year - 1, current_year}:
            raise ValueError("unexpected period")
    except (InvalidOperation, ValueError):
        year = None
        issues.append(SourceRowIssue("G", "year is absent or not current/comparative"))
    for index in _MONEY_COLUMNS:
        try:
            amounts[SOURCE_HEADERS[index]] = _integer(values[index])
        except (InvalidOperation, ValueError):
            amounts[SOURCE_HEADERS[index]] = None
            issues.append(SourceRowIssue(chr(ord("A") + index), "invalid exact rial amount"))
    if t5_code == "#NO_CACHED_VALUE":
        issues.append(SourceRowIssue("AA", "T5_CODE formula has no cached value"))
    return SourceRow(number, year, values, amounts, tuple(issues), t5_code)


def iter_source_rows(content: bytes, *, current_year: int) -> Iterator[SourceRow]:
    """Stream every nonempty physical row, including rows with diagnostics."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 1024 or sum(entry.file_size for entry in entries) > 2 * 1024**3:
                raise SourceLayoutError("workbook exceeds safe archive limits")
            path, strings_path = _parts(archive)
            shared = _shared_strings(archive, strings_path)
            previous = 0
            header_seen = False
            t5_header_seen = False
            with archive.open(path) as stream:
                for _, element in ET.iterparse(stream, events=("end",)):
                    if element.tag != _NS + "row":
                        continue
                    number = int(element.attrib["r"])
                    if number <= previous:
                        raise SourceLayoutError("Source physical row order is not strictly increasing")
                    previous = number
                    if number >= 2:
                        values, extensions = _read_cells(element, shared, number)
                        if number == 2:
                            for index, expected in enumerate(SOURCE_HEADERS):
                                if _normalize(values[index]) != _normalize(expected):
                                    raise SourceLayoutError(
                                        f"Source!{chr(ord('A') + index)}2: expected {expected}"
                                    )
                            extension_header = extensions[0] if extensions else None
                            if (
                                extension_header is not None
                                and _normalize(extension_header) != "T5_CODE"
                            ):
                                raise SourceLayoutError("Source!AA2: expected T5_CODE extension header")
                            t5_header_seen = extension_header is not None
                            header_seen = True
                        else:
                            if not header_seen:
                                raise SourceLayoutError("Source header row 2 is missing")
                            t5_code = extensions[0] if extensions else None
                            if t5_code is not None and not t5_header_seen:
                                raise SourceLayoutError("Source!AA: populated extension has no T5_CODE header")
                            if (
                                any(value is not None and value != "" for value in values)
                                or t5_code is not None
                            ):
                                yield _data_row(
                                    number, values, current_year,
                                    t5_code=t5_code if t5_header_seen else None,
                                )
                    element.clear()
            if not header_seen:
                raise SourceLayoutError("Source header row 2 is missing")
    except (BadZipFile, KeyError, ET.ParseError, IndexError, ValueError) as exc:
        if isinstance(exc, SourceLayoutError):
            raise
        raise SourceLayoutError("invalid XLSX workbook structure") from exc
