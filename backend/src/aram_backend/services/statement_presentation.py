"""Read-only shared current/prior persisted-statement presentation.

A persisted build is not automatically an authorised restatement or an
as-reported ledger: adjustments may have been applied at build time. Keep that
basis explicit. No source, import, restatement or opening value is invented.
"""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.money import round_half_up
from aram_backend.models import (
    FinancialStatement,
    FiscalYear,
    FiscalYearStatus,
    StatementLine,
    StatementType,
)
from aram_backend.services.statement_build import ALL_STATEMENTS, STATEMENT_LABELS_FA


def latest_statement(session: Session, year_id: int, code: str) -> FinancialStatement | None:
    return session.scalar(
        select(FinancialStatement)
        .where(
            FinancialStatement.year_id == year_id,
            FinancialStatement.statement_type == StatementType(code),
        )
        .order_by(FinancialStatement.version.desc())
        .limit(1)
    )


def ordered_lines(session: Session, statement_id: int) -> list[StatementLine]:
    return list(
        session.scalars(
            select(StatementLine)
            .where(StatementLine.statement_id == statement_id)
            .order_by(StatementLine.line_order)
        )
    )


def _key(line: StatementLine) -> tuple[str, str] | None:
    if line.lineage_json is not None:
        evidence = line.lineage_json
        note_data = evidence.get("note")
        if note_data:
            configuration = evidence.get("build_context", {}).get("note_configuration", {})
            return (note_data["note_number"], str(configuration.get("section", "")))
    note = line.target_note
    if note is None:
        return None
    return (note.note_number, str((note.configuration_json or {}).get("section", "")))


def _period(
    year: int, line: StatementLine | None, status: str, year_id: int | None
) -> dict[str, Any]:
    value = line.mapped_total if line is not None else None
    return {
        "year": year,
        "year_id": year_id,
        "basis": "persisted_statement",
        "unit": "rial",
        "status": status,
        "value_rial": str(value) if value is not None else None,
        "value_million": int(round_half_up(value / Decimal(1_000_000), 0))
        if value is not None
        else None,
        "provenance": {
            "statement_id": line.statement_id,
            "statement_version": line.statement.version,
            "line_id": line.id,
            "target_note_id": line.target_note_id,
            "note_number": line.target_note.note_number if line.target_note else None,
        }
        if line is not None
        else None,
    }


def collect_statement_presentation(
    session: Session, year_id: int, *, _capture_build: bool = False
) -> list[dict[str, Any]]:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ValueError(f"fiscal year {year_id} does not exist")
    prior = session.scalar(
        select(FiscalYear).where(
            FiscalYear.company_id == year.company_id, FiscalYear.year == year.year - 1
        )
    )
    payload = []
    for code in ALL_STATEMENTS:
        current = latest_statement(session, year_id, code)
        if current is None:
            continue
        if not _capture_build and current.presentation_json is not None:
            payload.append(deepcopy(current.presentation_json))
            continue
        previous = latest_statement(session, prior.id, code) if prior is not None else None
        current_lines = ordered_lines(session, current.id)
        prior_lines = ordered_lines(session, previous.id) if previous is not None else []
        by_key: dict[tuple[str, str], list[StatementLine]] = defaultdict(list)
        current_keys: dict[tuple[str, str], int] = defaultdict(int)
        for line in prior_lines:
            key = _key(line)
            if key is not None:
                by_key[key].append(line)
        for line in current_lines:
            key = _key(line)
            if key is not None:
                current_keys[key] += 1
        paired: set[int] = set()
        rows = []
        for line in current_lines:
            key = _key(line)
            matches = by_key.get(key, []) if key is not None else []
            match = None
            if prior is None:
                status = "missing_year"
            elif previous is None:
                status = "missing_statement"
            elif key is None:
                status = "missing_identity"
            elif len(matches) > 1 or current_keys[key] > 1:
                status = "ambiguous_identity"
            elif not matches:
                status = "missing_note"
            else:
                match = matches[0]
                paired.add(match.id)
                status = "available" if match.mapped_total is not None else "missing_value"
            periods = {
                "current": _period(
                    year.year,
                    line,
                    "available" if line.mapped_total is not None else "missing_value",
                    year.id,
                ),
                "comparative": _period(year.year - 1, match, status, prior.id if prior else None),
            }
            rows.append(
                {
                    "id": line.id,
                    "line_order": line.line_order,
                    "label": line.line_label,
                    "mapped_total": periods["current"]["value_rial"],
                    "mapped_total_rial": periods["current"]["value_rial"],
                    "mapped_total_million": periods["current"]["value_million"],
                    "target_note_id": line.target_note_id,
                    "periods": periods,
                }
            )
        protected_legacy = not _capture_build and year.status != FiscalYearStatus.DRAFT
        if protected_legacy:
            for row in rows:
                row["periods"]["comparative"] = _period(
                    year.year - 1, None, "historical_binding_unknown", prior.id if prior else None
                )
        payload.append(
            {
                "period_binding": "captured" if _capture_build else "legacy_unbound",
                "id": current.id,
                "type": code,
                "label_fa": STATEMENT_LABELS_FA.get(code, code),
                "version": current.version,
                "lines": rows,
                "unmatched_comparative_lines": [
                    {
                        "label": line.line_label,
                        "line_order": line.line_order,
                        "comparative": _period(
                            year.year - 1,
                            line,
                            "available" if line.mapped_total is not None else "missing_value",
                            prior.id if prior else None,
                        ),
                    }
                    for line in prior_lines
                    if line.id not in paired and not protected_legacy
                ],
            }
        )
    return payload


def presentation_rows(statement: dict[str, Any]) -> list[dict[str, Any]]:
    """Expose unmatched prior rows without overwriting legacy current values."""
    rows = list(statement.get("lines", []))
    for line in statement.get("unmatched_comparative_lines", []):
        prior = line["comparative"]
        rows.append(
            {
                "label": f"{line['label']} — ردیف سال قبل بدون تطبیق قطعی",
                "line_order": line["line_order"],
                "mapped_total_rial": None,
                "mapped_total_million": None,
                "periods": {
                    "current": {
                        "year": prior["year"] + 1,
                        "year_id": None,
                        "basis": "persisted_statement",
                        "unit": "rial",
                        "status": "missing_note",
                        "value_rial": None,
                        "value_million": None,
                        "provenance": None,
                    },
                    "comparative": prior,
                },
            }
        )
    return rows


def period_display(period: dict[str, Any]) -> str:
    """Human-readable MR value, never a fabricated zero for missing data."""
    if period.get("status") == "ambiguous_identity":
        return "تطبیق هویت مبهم است"
    value = period.get("value_million")
    if period.get("status") != "available" or value is None:
        return "مبلغ موجود نیست" if period.get("status") == "missing_value" else "منبع موجود نیست"
    return f"{value:,}"


def period_reference(period: dict[str, Any]) -> str:
    source = period.get("provenance")
    if not source:
        return "منبع موجود نیست"
    return f"صورت {source['statement_id']}، نسخه {source['statement_version']}، ردیف {source['line_id']}"
