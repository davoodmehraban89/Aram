"""Comprehensive mapping Excel import/export (Phase 2, booklet §15).

Round-trips account->note mappings through a governed workbook. Codes are text
(leading zeros preserved). Import is fail-closed: invalid rows are reported and
nothing partial is committed for them. Export joins mappings with note metadata
and the imported account names.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.normalization import normalize_code
from aram_backend.models import LedgerBalance, MappingRule, NoteDefinition

_HEADERS = (
    "account_code",
    "account_name",
    "target_note_number",
    "statement",
    "section",
    "mapping_type",
)
_VALID_STATEMENTS = {"BS", "IS", "CF", "EQ"}


class MappingImportError(ValueError):
    """Raised when a mapping workbook cannot be imported safely."""


@dataclass
class MappingImportResult:
    created: int = 0
    notes_created: int = 0
    errors: list[str] = field(default_factory=list)


def _latest_note(session: Session, year_id: int, note_number: str) -> NoteDefinition | None:
    return session.scalar(
        select(NoteDefinition)
        .where(NoteDefinition.year_id == year_id, NoteDefinition.note_number == note_number)
        .order_by(NoteDefinition.version.desc())
        .limit(1)
    )


def export_mappings_workbook(session: Session, year_id: int) -> bytes:
    rules = session.scalars(
        select(MappingRule).where(MappingRule.year_id == year_id).order_by(MappingRule.account_code)
    ).all()
    names: dict[str, str] = {}
    for balance in session.scalars(
        select(LedgerBalance).where(LedgerBalance.year_id == year_id)
    ).all():
        names.setdefault(balance.account_full_code, balance.account_name)

    wb = Workbook()
    ws = wb.active
    ws.title = "Mappings"
    ws.append(list(_HEADERS))
    for rule in rules:
        note = rule.target_note
        config = note.configuration_json if note else {}
        ws.append(
            [
                rule.account_code,
                names.get(rule.account_code, ""),
                note.note_number if note else "",
                config.get("statement", ""),
                config.get("section", ""),
                rule.mapping_type,
            ]
        )
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def import_mappings_workbook(session: Session, year_id: int, content: bytes) -> MappingImportResult:
    wb = load_workbook(BytesIO(content), read_only=True, data_only=True, keep_links=False)
    try:
        ws = wb["Mappings"] if "Mappings" in wb.sheetnames else wb.active
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        if header is None:
            raise MappingImportError("mapping workbook is empty")
        idx = {str(v).strip(): i for i, v in enumerate(header) if v is not None}
        missing = [h for h in _HEADERS if h not in idx and h != "account_name"]
        if missing:
            raise MappingImportError(f"mapping workbook missing columns: {missing}")

        result = MappingImportResult()
        for row_number, vals in enumerate(rows, start=2):
            if vals is None or not any(v is not None and str(v).strip() for v in vals):
                continue
            try:
                code = normalize_code(
                    vals[idx["account_code"]], row=row_number, field="account_code"
                )
                note_number = str(vals[idx["target_note_number"]]).strip()
                statement = str(vals[idx["statement"]]).strip().upper()
                section = str(vals[idx["section"]]).strip()
                mapping_type = str(vals[idx["mapping_type"]]).strip() or "closing"
                if not note_number:
                    raise ValueError("target_note_number is required")
                if statement not in _VALID_STATEMENTS:
                    raise ValueError(f"invalid statement '{statement}'")
                if not section:
                    raise ValueError("section is required")
            except (ValueError, KeyError) as exc:
                result.errors.append(f"row {row_number}: {exc}")
                continue

            note = _latest_note(session, year_id, note_number)
            if note is None:
                note = NoteDefinition(
                    year_id=year_id,
                    note_number=note_number,
                    title=note_number,
                    configuration_json={"statement": statement, "section": section},
                )
                session.add(note)
                session.flush()
                result.notes_created += 1

            existing = session.scalar(
                select(MappingRule).where(
                    MappingRule.year_id == year_id,
                    MappingRule.account_code == code,
                    MappingRule.target_note_id == note.id,
                )
            )
            if existing is not None:
                continue
            session.add(
                MappingRule(
                    year_id=year_id,
                    rule_key=f"{code}->{note.id}",
                    account_code=code,
                    target_note_id=note.id,
                    mapping_type=mapping_type,
                )
            )
            result.created += 1
        session.flush()
        return result
    finally:
        wb.close()


__all__ = [
    "export_mappings_workbook",
    "import_mappings_workbook",
    "MappingImportResult",
    "MappingImportError",
]
