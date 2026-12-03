"""Deterministic, in-memory Pilot statement engine (V1 workbench slice).

Scope and safety boundary
-------------------------
- Input is a Pilot workbook v0.1 that has passed ``preflight_pilot_workbook``.
- Everything is computed in memory. No source bytes, parsed rows, or reports
  are persisted, and no financial value is ever guessed or plugged.
- Closing balances are debit-positive (``opening + debit - credit = closing``
  is enforced by preflight). Display signs come from the explicit
  ``SECTION_POLICY`` below; unknown sections fail closed as exceptions.
- Only BS and IS are rendered in this slice. Mappings targeting CF/EQ are
  accepted by the contract but reported as deferred, never silently rendered.
- Output is always a working draft for review, never an official statement.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from aram_backend.pilot_workbook import (
    SHEET_HEADERS,
    PilotIssue,
    preflight_pilot_workbook,
)

ENGINE_VERSION = "1.1.0"

# Explicit sign policy: display = sign * closing (closing is debit-positive).
SECTION_POLICY: dict[str, dict[str, int]] = {
    "BS": {"Assets": 1, "Liabilities": -1, "Equity": -1},
    "IS": {"Revenue": -1, "Expenses": 1},
}
RENDERED_STATEMENTS = ("BS", "IS")
DEFERRED_STATEMENTS = ("CF", "EQ")
STATEMENT_LABELS_FA = {
    "BS": "ترازنامه",
    "IS": "صورت سود و زیان",
    "CF": "صورت جریان‌های نقدی",
    "EQ": "صورت تغییرات در حقوق مالکانه",
}
SECTION_LABELS_FA = {
    "Assets": "دارایی‌ها",
    "Liabilities": "بدهی‌ها",
    "Equity": "حقوق مالکانه",
    "Revenue": "درآمدها",
    "Expenses": "هزینه‌ها",
}

_ZERO = Decimal("0")


class PilotModelError(ValueError):
    """Raised when a workbook cannot be represented as a Pilot model."""

    def __init__(self, issues: list[PilotIssue]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(f"{i.code}@{i.sheet}:{i.row}" for i in issues))


@dataclass(frozen=True)
class PilotCompany:
    code: str
    name: str
    fiscal_year: int
    currency: str
    unit: str
    prepared_by: str
    status: str


@dataclass(frozen=True)
class PilotAccount:
    full_code: str
    name: str
    general_code: str
    general_name: str
    opening: Decimal
    debit: Decimal
    credit: Decimal
    closing: Decimal
    source_row: int
    row_status: str
    subsidiary_code: str = ""
    subsidiary_name: str = ""
    detail1_code: str = ""
    detail1_name: str = ""
    detail2_code: str = ""
    detail2_name: str = ""
    detail3_code: str = ""
    detail3_name: str = ""
    detail4_code: str = ""
    detail4_name: str = ""


@dataclass(frozen=True)
class NoteTarget:
    statement: str
    section: str
    note_number: str
    note_title: str
    subnote_code: str
    subnote_title: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.statement, self.section, self.note_number, self.subnote_code)


@dataclass(frozen=True)
class MappingEntry:
    account_code: str
    statement: str
    section: str
    note_number: str
    subnote_code: str
    approval_status: str
    reviewer: str
    source: str
    mapping_id: str

    @property
    def target_key(self) -> tuple[str, str, str, str]:
        return (self.statement, self.section, self.note_number, self.subnote_code)


@dataclass(frozen=True)
class PilotModel:
    company: PilotCompany
    accounts: dict[str, PilotAccount]
    notes: dict[tuple[str, str, str, str], NoteTarget]
    mappings: dict[str, MappingEntry]
    conflicts: dict[str, tuple[MappingEntry, ...]]
    source_sha256: str


@dataclass
class WorkingModel:
    """Mutable, in-session edit state. Same shape as PilotModel so every
    report/table/export function accepts it unchanged. Individual records
    remain frozen dataclasses; edits replace records, never mutate them."""

    company: PilotCompany
    accounts: dict[str, PilotAccount]
    notes: dict[tuple[str, str, str, str], NoteTarget]
    mappings: dict[str, MappingEntry]
    conflicts: dict[str, tuple[MappingEntry, ...]]
    source_sha256: str

    @classmethod
    def from_model(cls, model: PilotModel) -> WorkingModel:
        return cls(
            company=model.company,
            accounts=dict(model.accounts),
            notes=dict(model.notes),
            mappings=dict(model.mappings),
            conflicts=dict(model.conflicts),
            source_sha256=model.source_sha256,
        )

    def copy(self) -> WorkingModel:
        return WorkingModel(
            company=self.company,
            accounts=dict(self.accounts),
            notes=dict(self.notes),
            mappings=dict(self.mappings),
            conflicts=dict(self.conflicts),
            source_sha256=self.source_sha256,
        )


_HIERARCHY_CODE_FIELDS = (
    "general_code", "subsidiary_code", "detail1_code",
    "detail2_code", "detail3_code", "detail4_code",
)
_LEVEL_NAMES = ("General", "Subsidiary", "Detail1", "Detail2", "Detail3", "Detail4")


def hierarchy_codes(account: PilotAccount) -> tuple[str, ...]:
    return tuple(getattr(account, field) for field in _HIERARCHY_CODE_FIELDS)


def account_level_of(account: PilotAccount) -> str:
    """Deepest populated hierarchy level; General is always present."""
    codes = hierarchy_codes(account)
    depth = 1
    for index in range(1, len(codes)):
        if codes[index]:
            depth = index + 1
    return _LEVEL_NAMES[depth - 1]


def _rows(sheet: Any, headers: tuple[str, ...]) -> list[dict[str, Any]]:
    result = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        row = dict(zip(headers, values, strict=False))
        if any(v is not None and not (isinstance(v, str) and not v.strip()) for v in row.values()):
            result.append(row)
    return result


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value).strip())


def parse_pilot_model(workbook_bytes: bytes) -> PilotModel:
    """Parse a preflight-valid workbook into a typed, immutable model."""
    preflight = preflight_pilot_workbook(workbook_bytes)
    if not preflight.valid:
        raise PilotModelError(list(preflight.issues))

    workbook = load_workbook(BytesIO(workbook_bytes), read_only=True, data_only=True)
    parsed = {
        name: _rows(workbook[name], headers) for name, headers in SHEET_HEADERS.items()
    }
    workbook.close()

    company_rows = parsed["Company"]
    if len(company_rows) != 1:
        raise PilotModelError([PilotIssue(
            "ERROR", "WORKBENCH_SINGLE_COMPANY_REQUIRED", "Company", 0, "__sheet__",
            "The workbench renders exactly one company/fiscal year per workbook; "
            f"found {len(company_rows)} company rows.",
        )])
    crow = company_rows[0]
    company = PilotCompany(
        code=_text(crow["company_code"]),
        name=_text(crow["company_name"]),
        fiscal_year=int(crow["fiscal_year"]),
        currency=_text(crow["currency"]),
        unit=_text(crow["unit"]),
        prepared_by=_text(crow["prepared_by"]),
        status=_text(crow["status"]),
    )

    accounts: dict[str, PilotAccount] = {}
    for row in parsed["Accounts"]:
        account = PilotAccount(
            full_code=_text(row["account_full_code"]),
            name=_text(row["account_name"]),
            general_code=_text(row["general_code"]),
            general_name=_text(row["general_name"]),
            opening=_decimal(row["opening"]),
            debit=_decimal(row["debit"]),
            credit=_decimal(row["credit"]),
            closing=_decimal(row["closing"]),
            source_row=int(row["source_row"]),
            row_status=_text(row["row_status"]),
            subsidiary_code=_text(row["subsidiary_code"]),
            subsidiary_name=_text(row["subsidiary_name"]),
            detail1_code=_text(row["detail1_code"]),
            detail1_name=_text(row["detail1_name"]),
            detail2_code=_text(row["detail2_code"]),
            detail2_name=_text(row["detail2_name"]),
            detail3_code=_text(row["detail3_code"]),
            detail3_name=_text(row["detail3_name"]),
            detail4_code=_text(row["detail4_code"]),
            detail4_name=_text(row["detail4_name"]),
        )
        accounts[account.full_code] = account
    accounts = dict(sorted(accounts.items()))

    notes: dict[tuple[str, str, str, str], NoteTarget] = {}
    for row in parsed["Notes"]:
        note = NoteTarget(
            statement=_text(row["statement"]),
            section=_text(row["statement_section"]),
            note_number=_text(row["note_number"]),
            note_title=_text(row["note_title"]),
            subnote_code=_text(row["subnote_code"]),
            subnote_title=_text(row["subnote_title"]),
        )
        notes[note.key] = note

    mappings: dict[str, MappingEntry] = {}
    conflicts: dict[str, tuple[MappingEntry, ...]] = {}
    for row in parsed["Mapping"]:
        entry = MappingEntry(
            account_code=_text(row["account_full_code"]),
            statement=_text(row["target_statement"]),
            section=_text(row["statement_section"]),
            note_number=_text(row["note_number"]),
            subnote_code=_text(row["subnote_code"]),
            approval_status=_text(row["approval_status"]),
            reviewer=_text(row["reviewer"]),
            source=_text(row["source"]),
            mapping_id=_text(row["mapping_id"]),
        )
        existing = mappings.get(entry.account_code)
        if entry.account_code in conflicts:
            conflicts[entry.account_code] += (entry,)
        elif existing is None:
            mappings[entry.account_code] = entry
        elif existing.target_key != entry.target_key:
            conflicts[entry.account_code] = (existing, entry)
            del mappings[entry.account_code]
        # Identical duplicate targets are deduplicated deterministically.

    return PilotModel(
        company=company,
        accounts=accounts,
        notes=notes,
        mappings=mappings,
        conflicts=conflicts,
        source_sha256=hashlib.sha256(workbook_bytes).hexdigest(),
    )


def _amount(value: Decimal) -> str:
    """Exact decimal as string; JSON never loses precision through floats."""
    return format(value, "f")


def _account_json(account: PilotAccount, mapping: MappingEntry | None, sign: int | None) -> dict:
    payload = {
        "code": account.full_code,
        "name": account.name,
        "closing": _amount(account.closing),
        "source_row": account.source_row,
        "row_status": account.row_status,
    }
    if sign is not None:
        payload["display"] = _amount(sign * account.closing)
    if mapping is not None:
        payload["approval_status"] = mapping.approval_status
    return payload


def build_report(model: PilotModel, mappings: dict[str, MappingEntry]) -> dict:
    """Compute coverage, exceptions, checks and BS/IS drafts deterministically."""
    exceptions: list[dict] = []
    buckets: dict[tuple[str, str, str, str], list[tuple[PilotAccount, MappingEntry]]] = {}
    mapped_count = 0

    for code, account in model.accounts.items():
        resolved = mappings.get(code)
        if code in model.conflicts and not (resolved and resolved.source == "workbench"):
            exceptions.append({
                "code": "MAPPING_CONFLICT",
                "account_code": code,
                "account_name": account.name,
                "closing": _amount(account.closing),
                "source_row": account.source_row,
                "details": "چند نگاشت با مقصدهای متفاوت برای این حساب وجود دارد؛ "
                           "تا رفع تعارض، حساب در صورت‌ها منظور نمی‌شود.",
            })
            continue
        mapping = mappings.get(code)
        if mapping is None:
            exceptions.append({
                "code": "UNMAPPED_ACCOUNT",
                "account_code": code,
                "account_name": account.name,
                "closing": _amount(account.closing),
                "source_row": account.source_row,
                "details": "حساب نگاشت نشده است؛ مقصد آن را در زبانهٔ نگاشت تعیین کنید.",
            })
            continue
        mapped_count += 1
        if mapping.statement in DEFERRED_STATEMENTS:
            exceptions.append({
                "code": "DEFERRED_STATEMENT",
                "account_code": code,
                "account_name": account.name,
                "closing": _amount(account.closing),
                "source_row": account.source_row,
                "details": f"مقصد {mapping.statement} در این نسخه رندر نمی‌شود؛ "
                           "موتور جریان نقدی/تغییرات حقوق مالکانه در گام بعدی است.",
            })
            continue
        policy = SECTION_POLICY.get(mapping.statement, {})
        if mapping.section not in policy:
            exceptions.append({
                "code": "UNSUPPORTED_SECTION",
                "account_code": code,
                "account_name": account.name,
                "closing": _amount(account.closing),
                "source_row": account.source_row,
                "details": f"بخش «{mapping.section}» در سیاست علامت صریح تعریف نشده است؛ "
                           "حدس زدن ممنوع است.",
            })
            continue
        buckets.setdefault(mapping.target_key, []).append((account, mapping))

    statements: dict[str, dict] = {}
    section_totals: dict[tuple[str, str], Decimal] = {}
    for statement in RENDERED_STATEMENTS:
        sections = []
        for section, sign in SECTION_POLICY[statement].items():
            lines = []
            for key in sorted(k for k in buckets if k[0] == statement and k[1] == section):
                members = buckets[key]
                note = model.notes.get(key)
                line_total = sum((sign * a.closing for a, _ in members), _ZERO)
                lines.append({
                    "note_number": key[2],
                    "note_title": note.note_title if note else "",
                    "subnote_code": key[3],
                    "subnote_title": note.subnote_title if note else "",
                    "total": _amount(line_total),
                    "accounts": [
                        _account_json(a, m, sign)
                        for a, m in sorted(members, key=lambda item: item[0].full_code)
                    ],
                })
            total = sum((Decimal(line["total"]) for line in lines), _ZERO)
            section_totals[(statement, section)] = total
            sections.append({
                "name": section,
                "label_fa": SECTION_LABELS_FA.get(section, section),
                "total": _amount(total),
                "lines": lines,
            })
        statements[statement] = {"label_fa": STATEMENT_LABELS_FA[statement], "sections": sections}

    assets = section_totals[("BS", "Assets")]
    liabilities = section_totals[("BS", "Liabilities")]
    equity = section_totals[("BS", "Equity")]
    revenue = section_totals[("IS", "Revenue")]
    expenses = section_totals[("IS", "Expenses")]
    profit = revenue - expenses
    trial_balance_sum = sum((a.closing for a in model.accounts.values()), _ZERO)
    equation_residual = assets - liabilities - equity - profit
    all_approved = bool(mappings) and all(
        m.approval_status == "Approved" for m in mappings.values()
    )

    checks = [
        {
            "code": "NON_EMPTY_ACCOUNTS",
            "name_fa": "وجود حساب‌های منبع",
            "passed": bool(model.accounts),
            "amount": None,
            "details": f"{len(model.accounts)} حساب در فایل ورودی ثبت شده است.",
        },
        {
            "code": "TRIAL_BALANCE_CLOSED",
            "name_fa": "تراز بودن مانده‌های دفتر کل",
            "passed": trial_balance_sum == _ZERO,
            "amount": _amount(trial_balance_sum),
            "details": "جمع مانده‌های پایان دوره (بدهکار مثبت) باید صفر باشد.",
        },
        {
            "code": "FULL_COVERAGE",
            "name_fa": "پوشش کامل نگاشت",
            "passed": not exceptions,
            "amount": None,
            "details": f"{len(exceptions)} استثنا باقی مانده است." if exceptions
                       else "همهٔ حساب‌ها نگاشت معتبر دارند.",
        },
        {
            "code": "ACCOUNTING_EQUATION",
            "name_fa": "معادلهٔ حسابداری",
            "passed": equation_residual == _ZERO,
            "amount": _amount(equation_residual),
            "details": "دارایی‌ها − بدهی‌ها − حقوق مالکانه − سود دوره باید صفر باشد.",
        },
        {
            "code": "MAPPINGS_APPROVED",
            "name_fa": "تأیید همهٔ نگاشت‌ها",
            "passed": all_approved,
            "amount": None,
            "details": "همهٔ نگاشت‌های مؤثر وضعیت Approved دارند." if all_approved
                       else "برخی نگاشت‌ها هنوز Approved نیستند؛ خروجی پیش‌نویس می‌ماند.",
        },
    ]
    complete = all(c["passed"] for c in checks if c["code"] != "MAPPINGS_APPROVED")
    label = (
        "COMPLETE_APPROVED" if complete and all_approved
        else "COMPLETE_DRAFT" if complete
        else "INCOMPLETE"
    )

    return {
        "engine_version": ENGINE_VERSION,
        "company": {
            "code": model.company.code,
            "name": model.company.name,
            "fiscal_year": model.company.fiscal_year,
            "currency": model.company.currency,
            "unit": model.company.unit,
            "prepared_by": model.company.prepared_by,
            "status": model.company.status,
        },
        "source_sha256": model.source_sha256,
        "status": {"label": label, "complete": complete, "all_mappings_approved": all_approved},
        "coverage": {
            "total_accounts": len(model.accounts),
            "mapped_accounts": mapped_count,
            "exception_count": len(exceptions),
        },
        "totals": {
            "assets": _amount(assets),
            "liabilities": _amount(liabilities),
            "equity": _amount(equity),
            "liabilities_and_equity": _amount(liabilities + equity),
            "revenue": _amount(revenue),
            "expenses": _amount(expenses),
            "profit": _amount(profit),
        },
        "checks": checks,
        "statements": statements,
        "exceptions": exceptions,
    }


def accounts_table(model: PilotModel, mappings: dict[str, MappingEntry]) -> list[dict]:
    rows = []
    for code, account in model.accounts.items():
        mapping = mappings.get(code)
        rows.append({
            **_account_json(account, mapping, None),
            "general_code": account.general_code,
            "general_name": account.general_name,
            "conflict": code in model.conflicts
                        and not (mapping and mapping.source == "workbench"),
            "mapping": None if mapping is None else {
                "statement": mapping.statement,
                "section": mapping.section,
                "note_number": mapping.note_number,
                "subnote_code": mapping.subnote_code,
                "approval_status": mapping.approval_status,
                "reviewer": mapping.reviewer,
                "source": mapping.source,
                "mapping_id": mapping.mapping_id,
            },
        })
    return rows


def notes_table(model: PilotModel) -> list[dict]:
    return [
        {
            "statement": note.statement,
            "section": note.section,
            "note_number": note.note_number,
            "note_title": note.note_title,
            "subnote_code": note.subnote_code,
            "subnote_title": note.subnote_title,
        }
        for note in sorted(model.notes.values(), key=lambda n: n.key)
    ]


def export_report_workbook(
    model: PilotModel,
    mappings: dict[str, MappingEntry],
    report: dict,
    audit_trail: list[dict],
    source_label: str,
) -> bytes:
    """Render the reviewable Excel output. Values are derived, never invented."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E78")
    title_font = Font(bold=True, size=13)

    def sheet(name: str, headers: tuple[str, ...]) -> Any:
        ws = workbook.create_sheet(name)
        ws.append(headers)
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
        ws.freeze_panes = "A2"
        ws.sheet_view.rightToLeft = True
        for column in range(1, len(headers) + 1):
            ws.column_dimensions[ws.cell(1, column).column_letter].width = 22
        return ws

    info = sheet("Info", ("field", "value"))
    company = report["company"]
    for field_name, value in (
        ("company_code", company["code"]),
        ("company_name", company["name"]),
        ("fiscal_year", company["fiscal_year"]),
        ("unit", company["unit"]),
        ("source", source_label),
        ("source_sha256", report["source_sha256"]),
        ("engine_version", ENGINE_VERSION),
        ("generated_at_utc", datetime.now(UTC).isoformat(timespec="seconds")),
        ("status", report["status"]["label"]),
        ("disclaimer", "خروجی پیش‌نویس کاری برای بررسی است؛ صورت مالی رسمی نیست. "
                       "هیچ مبلغی حدس زده یا جایگزین نشده است."),
    ):
        info.append((field_name, value))
    if source_label == "demo":
        info.append(("synthetic_data", "TRUE — داده‌های دمو کاملاً ساختگی و غیرواقعی هستند."))
    info.column_dimensions["B"].width = 80

    checks = sheet("Checks", ("check_code", "name_fa", "passed", "amount", "details"))
    for check in report["checks"]:
        checks.append((
            check["code"], check["name_fa"], "PASS" if check["passed"] else "FAIL",
            float(check["amount"]) if check["amount"] is not None else None,
            check["details"],
        ))

    for statement in RENDERED_STATEMENTS:
        data = report["statements"][statement]
        ws = sheet(
            "BalanceSheet" if statement == "BS" else "IncomeStatement",
            ("level", "section", "note", "title", "amount", "account_code", "source_row"),
        )
        ws.append(("title", "", "", f"{data['label_fa']} — {company['name']} — {company['fiscal_year']}", None, "", None))
        ws.cell(ws.max_row, 4).font = title_font
        for section in data["sections"]:
            ws.append(("section", section["name"], "", section["label_fa"], float(section["total"]), "", None))
            ws.cell(ws.max_row, 5).font = Font(bold=True)
            for line in section["lines"]:
                title = line["note_title"]
                if line["subnote_code"]:
                    title += f" / {line['subnote_code']} {line['subnote_title']}".rstrip()
                ws.append(("note", section["name"], line["note_number"], title, float(line["total"]), "", None))
                for account in line["accounts"]:
                    ws.append((
                        "account", section["name"], line["note_number"], account["name"],
                        float(account["display"]), account["code"], account["source_row"],
                    ))
                    ws.cell(ws.max_row, 4).alignment = Alignment(indent=1)
        if statement == "IS":
            ws.append(("total", "", "", "سود (زیان) دوره", float(report["totals"]["profit"]), "", None))
            ws.cell(ws.max_row, 5).font = Font(bold=True)
        ws.column_dimensions["D"].width = 48

    coverage = sheet("Coverage", (
        "account_code", "account_name", "closing", "source_row", "statement",
        "section", "note_number", "subnote_code", "approval_status", "mapping_source",
    ))
    for row in accounts_table(model, mappings):
        mapping = row["mapping"] or {}
        coverage.append((
            row["code"], row["name"], float(row["closing"]), row["source_row"],
            mapping.get("statement"), mapping.get("section"), mapping.get("note_number"),
            mapping.get("subnote_code"), mapping.get("approval_status"), mapping.get("source"),
        ))

    exceptions = sheet("Exceptions", ("code", "account_code", "account_name", "closing", "source_row", "details"))
    for item in report["exceptions"]:
        exceptions.append((
            item["code"], item["account_code"], item["account_name"],
            float(item["closing"]), item["source_row"], item["details"],
        ))
    exceptions.column_dimensions["F"].width = 70

    trail = sheet("AuditTrail", ("at_utc", "actor", "account_code", "action", "before", "after"))
    for entry in audit_trail:
        trail.append((
            entry["at"], entry["actor"], entry["account_code"], entry["action"],
            entry["before"], entry["after"],
        ))
    trail.column_dimensions["E"].width = 46
    trail.column_dimensions["F"].width = 46

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def export_working_workbook(model: WorkingModel) -> bytes:
    """Serialize the full working state back to a valid Pilot v0.1 workbook.

    This is the durable "save workspace" artifact: re-uploading it rebuilds
    the same accounts, notes, mappings and company. Codes are written as text
    and mapping hierarchy is derived from each account so preflight passes.
    """
    workbook = Workbook()
    workbook.remove(workbook.active)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E78")
    sheets: dict[str, Any] = {}
    for name, headers in SHEET_HEADERS.items():
        ws = workbook.create_sheet(name)
        ws.append(headers)
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
        ws.freeze_panes = "A2"
        ws.sheet_view.rightToLeft = True
        sheets[name] = ws

    def row(sheet: str, values: dict) -> None:
        sheets[sheet].append(tuple(values.get(h) for h in SHEET_HEADERS[sheet]))

    company = model.company
    row("Company", {
        "company_code": company.code, "company_name": company.name,
        "fiscal_year": company.fiscal_year, "currency": company.currency,
        "unit": company.unit, "prepared_by": company.prepared_by,
        "status": company.status or "Draft",
    })

    for account in model.accounts.values():
        codes = hierarchy_codes(account)
        names = (
            account.general_name, account.subsidiary_name, account.detail1_name,
            account.detail2_name, account.detail3_name, account.detail4_name,
        )
        values = {
            "company_code": company.code, "fiscal_year": company.fiscal_year,
            "account_full_code": account.full_code, "account_name": account.name,
            "opening": float(account.opening), "debit": float(account.debit),
            "credit": float(account.credit), "closing": float(account.closing),
            "source_row": account.source_row, "row_status": account.row_status or "Draft",
            "closing_delta": 0,
        }
        for index, field_name in enumerate(_HIERARCHY_CODE_FIELDS):
            values[field_name] = codes[index] or None
            values[field_name.replace("_code", "_name")] = names[index] or None
        row("Accounts", values)

    for note in model.notes.values():
        row("Notes", {
            "company_code": company.code, "fiscal_year": company.fiscal_year,
            "statement": note.statement, "statement_section": note.section,
            "note_number": note.note_number, "note_title": note.note_title,
            "subnote_code": note.subnote_code or None,
            "subnote_title": note.subnote_title or None,
        })

    today = datetime.now(UTC).date().isoformat()
    for mapping in model.mappings.values():
        account = model.accounts.get(mapping.account_code)
        if account is None:
            continue
        codes = hierarchy_codes(account)
        approved = mapping.approval_status == "Approved"
        reviewed = mapping.approval_status in {"Reviewed", "Approved"}
        values = {
            "mapping_id": mapping.mapping_id or f"WB-{mapping.account_code}",
            "company_code": company.code, "fiscal_year": company.fiscal_year,
            "account_full_code": mapping.account_code,
            "account_level": account_level_of(account),
            "target_statement": mapping.statement, "statement_section": mapping.section,
            "note_number": mapping.note_number, "subnote_code": mapping.subnote_code or None,
            "mapping_version": 1, "approval_status": mapping.approval_status or "Draft",
            "reviewer": mapping.reviewer or (company.prepared_by or "workbench"),
            "review_date": today if reviewed else None,
            "source": mapping.source or "workbench",
            "validation_status": "Valid" if approved else "Pending",
        }
        for index, field_name in enumerate(_HIERARCHY_CODE_FIELDS):
            values[field_name] = codes[index] or None
        row("Mapping", values)

    sheets["Guide_FA"].append(
        ("ذخیرهٔ کارگاه", "این فایل خروجی «ذخیرهٔ کارگاه» است؛ برای ادامهٔ کار دوباره آپلودش کنید.")
    )
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()
