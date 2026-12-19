"""Additive Pilot v0.2 contract; no implicit persistence or financial cutover.

Rows remain raw. split_periods returns independent company/year payloads and
comparative metadata, never merges two years or replaces source identities.
"""

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from aram_backend.pilot_workbook import SHEET_HEADERS, PilotIssue, PilotPreflightResult

HEADERS_V02 = dict(SHEET_HEADERS)
HEADERS_V02["Accounts"] += ("detail5_code", "detail5_name", "entry_type")
HEADERS_V02["Mapping"] += ("entry_type", "cap_class", "note_status", "paired_with")
STATUSES = {"Mapped", "NoNote_PairedZeroNet", "EquityOnly", "ExcludedSystem", "Unresolved"}


def read_v02(content: bytes) -> dict[str, list[tuple[int, dict[str, Any]]]]:
    book = load_workbook(BytesIO(content), read_only=True, data_only=False)
    try:
        for name, headers in HEADERS_V02.items():
            if name not in book.sheetnames:
                raise ValueError(f"Missing sheet: {name}")
            if tuple(c.value for c in book[name][1]) != headers:
                raise ValueError(f"Invalid v0.2 headers: {name}")
        return {
            name: [
                (number, dict(zip(headers, values, strict=True)))
                for number, values in enumerate(
                    book[name].iter_rows(min_row=2, values_only=True), 2
                )
                if any(v is not None for v in values)
            ]
            for name, headers in HEADERS_V02.items()
        }
    finally:
        book.close()


def preflight_v02(
    content: bytes, *, excluded_system_accounts: frozenset[str] = frozenset()
) -> PilotPreflightResult:
    try:
        sheets = read_v02(content)
    except (ValueError, OSError, KeyError, BadZipFile, InvalidFileException) as exc:
        issue = PilotIssue("ERROR", "INVALID_WORKBOOK", "__workbook__", 0, "", str(exc))
        return PilotPreflightResult(False, (issue,), {"ERROR": 1})
    return validate_v02_sheets(sheets, excluded_system_accounts=excluded_system_accounts)


def validate_v02_sheets(
    sheets: dict[str, list[tuple[int, dict[str, Any]]]],
    *,
    excluded_system_accounts: frozenset[str] = frozenset(),
) -> PilotPreflightResult:
    issues: list[PilotIssue] = []

    def issue(code, sheet, row, field, message, severity="ERROR"):
        issues.append(PilotIssue(severity, code, sheet, row, field, message))

    companies = set()
    if not sheets["Company"]:
        issue("MISSING_COMPANY", "Company", 0, "company_code", "At least one period is required.")
    for number, row in sheets["Company"]:
        company, year = row["company_code"], row["fiscal_year"]
        if row["status"] not in {"Draft", "Approved", "Locked"}:
            issue("INVALID_LIFECYCLE", "Company", number, "status", "Invalid company status.")
        if (
            not isinstance(company, str)
            or not company.strip()
            or type(year) is not int
            or year <= 0
        ):
            issue(
                "INVALID_COMPANY_YEAR",
                "Company",
                number,
                "fiscal_year",
                "Company text and positive integer year required.",
            )
        else:
            if (company, year) in companies:
                issue(
                    "DUPLICATE_COMPANY_YEAR", "Company", number, "company_code", "Duplicate period."
                )
            companies.add((company, year))
    seen_rows = set()
    seen_accounts = set()
    mapping_ids = set()
    for name in ("Accounts", "Mapping", "Notes"):
        for number, row in sheets[name]:
            scope = (row["company_code"], row["fiscal_year"])
            if scope not in companies:
                issue(
                    "UNKNOWN_COMPANY_YEAR",
                    name,
                    number,
                    "company_code",
                    "Period must be declared explicitly.",
                )
            for field, value in row.items():
                if (
                    (
                        field.endswith("_code")
                        or field
                        in {
                            "account_full_code",
                            "entry_type",
                            "paired_with",
                            "note_number",
                            "mapping_id",
                        }
                    )
                    and value is not None
                    and not isinstance(value, str)
                ):
                    issue("CODE_MUST_BE_TEXT", name, number, field, "Codes must remain text.")
                if isinstance(value, str) and value.startswith("="):
                    issue(
                        "FORMULA_NOT_ALLOWED",
                        name,
                        number,
                        field,
                        "Source cells must be values, not formulas.",
                    )
            if name not in {"Accounts", "Mapping"}:
                continue
            if (
                not row["account_full_code"]
                or not str(row["entry_type"] or "").strip()
                or row["entry_type"] != str(row["entry_type"]).upper()
            ):
                issue(
                    "INVALID_ACCOUNT_TYPE",
                    name,
                    number,
                    "entry_type",
                    "Account and uppercase entry type required.",
                )
            if name == "Mapping":
                identity = (*scope, row["mapping_id"])
                if not row["mapping_id"] or identity in mapping_ids:
                    issue(
                        "DUPLICATE_OR_MISSING_MAPPING_ID",
                        name,
                        number,
                        "mapping_id",
                        "Unique mapping identity per period required.",
                    )
                mapping_ids.add(identity)
                if row["account_level"] not in {
                    None,
                    "",
                    "General",
                    "Subsidiary",
                    "Detail1",
                    "Detail2",
                    "Detail3",
                    "Detail4",
                    "Detail5",
                }:
                    issue(
                        "INVALID_ACCOUNT_LEVEL",
                        name,
                        number,
                        "account_level",
                        "Unknown hierarchy level.",
                    )
                if row["note_status"] not in STATUSES:
                    issue(
                        "INVALID_NOTE_STATUS", name, number, "note_status", "Unknown disposition."
                    )
                if row["cap_class"] not in (None, "", "Current", "Capital"):
                    issue(
                        "INVALID_CAP_CLASS",
                        name,
                        number,
                        "cap_class",
                        "Current or Capital required when supplied.",
                    )
                if row["note_status"] == "Mapped" and not row["note_number"]:
                    issue("MISSING_NOTE", name, number, "note_number", "Mapped requires a note.")
                if row["note_status"] == "Unresolved":
                    issue(
                        "UNRESOLVED_MAPPING",
                        name,
                        number,
                        "note_status",
                        "Not approved for financial use.",
                        "WARNING",
                    )
                continue
            if row["row_status"] not in {"Draft", "Reviewed", "Approved"}:
                issue("INVALID_LIFECYCLE", name, number, "row_status", "Invalid raw-row status.")
            source_row = row["source_row"]
            raw_key = (*scope, source_row)
            if type(source_row) is not int or source_row <= 0 or raw_key in seen_rows:
                issue(
                    "DUPLICATE_OR_INVALID_SOURCE_ROW",
                    name,
                    number,
                    "source_row",
                    "Unique positive source row required per period.",
                )
            seen_rows.add(raw_key)
            account_key = (*scope, row["account_full_code"], row["entry_type"])
            if account_key in seen_accounts:
                issue(
                    "REPEATED_ACCOUNT",
                    name,
                    number,
                    "account_full_code",
                    "Raw row retained; aggregation is a compute-layer concern.",
                    "WARNING",
                )
            seen_accounts.add(account_key)
            try:
                amounts = [
                    Decimal(str(row[f]))
                    for f in ("opening", "debit", "credit", "closing", "closing_delta")
                ]
                if any(not v.is_finite() for v in amounts):
                    raise ValueError("nonfinite")
                fields = ("opening", "debit", "credit", "closing", "closing_delta")
                for field, amount in zip(fields, amounts, strict=True):
                    if not isinstance(row[field], str) and abs(amount) > 2**53 - 1:
                        issue(
                            "EXACT_AMOUNT_MUST_BE_TEXT",
                            name,
                            number,
                            field,
                            "Large exact amounts must be supplied as text.",
                        )
                opening, debit, credit, closing, declared = amounts
                delta = opening + debit - credit - closing
                if delta != declared:
                    issue(
                        "CLOSING_DELTA_MISMATCH",
                        name,
                        number,
                        "closing_delta",
                        "Declared delta differs from computed delta.",
                    )
                if delta:
                    excluded = (
                        row["account_full_code"] in excluded_system_accounts
                        or row["subsidiary_code"] in excluded_system_accounts
                    )
                    issue(
                        "EXCLUDED_SYSTEM_DELTA" if excluded else "NON_ZERO_CLOSING_DELTA",
                        name,
                        number,
                        "closing_delta",
                        str(delta),
                        "WARNING" if excluded else "ERROR",
                    )
            except (InvalidOperation, ValueError, TypeError):
                issue(
                    "INVALID_AMOUNT",
                    name,
                    number,
                    "opening",
                    "Finite decimal source values required.",
                )
    counts = dict(Counter(i.severity for i in issues))
    return PilotPreflightResult(not counts.get("ERROR"), tuple(issues), counts)


def split_periods(
    content: bytes, *, excluded_system_accounts: frozenset[str] = frozenset()
) -> list[dict[str, Any]]:
    """Validated import staging; caller owns durable transaction and provenance."""
    result = preflight_v02(content, excluded_system_accounts=excluded_system_accounts)
    if not result.valid:
        raise ValueError("v0.2 preflight failed")
    sheets = read_v02(content)
    years = defaultdict(set)
    for _, company in sheets["Company"]:
        years[company["company_code"]].add(company["fiscal_year"])
    return [
        dict(
            company_code=company,
            fiscal_year=year,
            comparative=year < max(company_years),
            sheets={
                name: [
                    row
                    for _, row in sheets[name]
                    if row["company_code"] == company and row["fiscal_year"] == year
                ]
                for name in ("Company", "Accounts", "Notes", "Mapping")
            },
        )
        for company, company_years in sorted(years.items())
        for year in sorted(company_years)
    ]


def mapping_effects(
    content: bytes, *, excluded_system_accounts: frozenset[str] = frozenset()
) -> list[dict[str, Any]]:
    """Read-only candidate attribution, never resolves overlaps by row order.

    Amounts remain exact decimal text. Every result retains the physical workbook
    row and original source_row. Unresolved/multi-match rows are NOT operational
    mappings; callers must keep their balances in explicit exceptions.
    """
    sheets = read_v02(content)
    validation = validate_v02_sheets(sheets, excluded_system_accounts=excluded_system_accounts)
    if not validation.valid:
        raise ValueError("v0.2 preflight failed")
    return mapping_effects_from_sheets(sheets)


def mapping_effects_from_sheets(
    sheets: dict[str, list[tuple[int, dict[str, Any]]]],
) -> list[dict[str, Any]]:
    """Calculate attribution from sheets already checked by v0.2 preflight."""
    results = []
    account_fields = ("company_code", "fiscal_year", "account_full_code", "entry_type")
    mappings = defaultdict(list)
    for physical, mapping in sheets["Mapping"]:
        mappings[tuple(mapping[field] for field in account_fields)].append((physical, mapping))
    note_fields = ("company_code", "fiscal_year", "note_number", "subnote_code")
    notes = defaultdict(list)
    for _, note in sheets["Notes"]:
        notes[tuple(note[field] or "" for field in note_fields)].append(note)
    for physical, account in sheets["Accounts"]:
        matches = []
        key = tuple(account[field] for field in account_fields)
        for mapping_row, mapping in mappings[key]:
            if any(
                mapping.get(f"detail{level}_code")
                not in (None, "", account.get(f"detail{level}_code"))
                for level in range(1, 6)
            ):
                continue
            matches.append((mapping_row, mapping))
        unique = len(matches) == 1
        chosen = matches[0][1] if unique else None
        # cap_class is not present in v0.1 Accounts: do not invent a discriminator.
        missing_cap = any(m.get("cap_class") not in (None, "") for _, m in matches)
        detail = chosen["account_level"] if chosen else None
        missing_detail = bool(
            chosen
            and detail
            and detail.startswith("Detail")
            and not chosen.get(f"{detail.lower()}_code")
        )
        invalid_target = False
        if chosen and chosen["note_status"] == "Mapped":
            candidates = notes[tuple(chosen[field] or "" for field in note_fields)]
            invalid_target = len(candidates) != 1 or any(
                chosen[field] and chosen[field] != candidates[0][target]
                for field, target in (
                    ("target_statement", "statement"),
                    ("statement_section", "statement_section"),
                )
            )
        disposition = (
            chosen["note_status"]
            if chosen and not (missing_cap or missing_detail or invalid_target)
            else "Unresolved"
        )
        results.append(
            dict(
                sheet="Accounts",
                row=physical,
                source_row=account["source_row"],
                company_code=account["company_code"],
                fiscal_year=account["fiscal_year"],
                account_full_code=account["account_full_code"],
                entry_type=account["entry_type"],
                closing=str(Decimal(str(account["closing"]))),
                note_status=disposition,
                note_number=chosen["note_number"] if chosen and disposition == "Mapped" else None,
                candidates=[
                    dict(row=n, mapping_id=m["mapping_id"], note_number=m["note_number"])
                    for n, m in matches
                ],
                reason="missing_cap_discriminator"
                if missing_cap
                else "missing_detail_discriminator"
                if missing_detail
                else "missing_or_incompatible_note"
                if invalid_target
                else "ambiguous_mapping"
                if len(matches) > 1
                else "unmapped_account"
                if not matches
                else "source_disposition",
            )
        )
    return results
