"""HTTP API for the persistent, audited vertical slice (Phase 1, ADR-018).

Company/year setup -> source upload + year-filtered import -> notes + mappings ->
statement build -> drill-down to source file/sheet/row. All mutations are
year-isolated and subject to the D-07 immutability guards.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aram_backend.auth import current_user, require_launch
from aram_backend.config import get_settings
from aram_backend.database import get_session
from aram_backend.domain.controls import run_controls
from aram_backend.ingestion import SourceRegistrationError, register_source_document
from aram_backend.ledger_parser import LedgerParseError, SkippedRow, parse_ledger
from aram_backend.mapping_source_parser import MappingSourceParseError
from aram_backend.models import (
    Company,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    NoteRow,
    StatementLine,
    User,
    UserRole,
)
from aram_backend.services.analysis_view import (
    OWNER_GATED_KEYS,
    AnalysisViewError,
    OwnerGatedInputs,
    build_analysis_views,
)
from aram_backend.services.approval import ApprovalError, AuditedApprovalRefusal, approve_year
from aram_backend.services.control_context import build_control_context, load_mappings, load_rows
from aram_backend.services.ledger_import import import_ledger_balances
from aram_backend.services.ledger_source_import import (
    MAX_SOURCE_LEDGER_BYTES,
    LedgerSourceConflict,
    LedgerSourceError,
    confirm_source_ledger,
    list_ledger_source_rows,
    list_ledger_source_versions,
    preview_source_ledger,
)
from aram_backend.services.mapping_io import (
    MappingImportError,
    export_mappings_workbook,
    import_mappings_workbook,
)
from aram_backend.services.mapping_source import (
    MAX_MAPPING_SOURCE_BYTES,
    MappingSourceError,
    confirm_mapping_source,
    list_mapping_source_versions,
    preview_mapping_source,
)
from aram_backend.services.mapping_workflow import (
    CarryForwardError,
    carry_forward_mappings,
    unknown_accounts,
)
from aram_backend.services.note_engine import NoteEngineError, evaluate_note
from aram_backend.services.partial_transfer import (
    PartialTransferConflict,
    PartialTransferError,
    create_partial_transfer,
    list_partial_transfers,
    list_mapping_destinations,
)
from aram_backend.services.print_render import PrintRenderError, render_pdf, render_word
from aram_backend.services.source_store import SourceStore, SourceStoreError
from aram_backend.services.statement_build import (
    SECTION_LABELS_FA,
    StatementBuildError,
    build_statements,
    drill_down,
)
from aram_backend.services.statement_compare import compare_built_statements
from aram_backend.services.statement_export import (
    StatementExportError,
    collect_export,
    export_statements_json_bytes,
    export_statements_word_ready,
    export_statements_workbook,
)
from aram_backend.services.statement_presentation import collect_statement_presentation
from aram_backend.services.users import AuthorizationError, ensure_role
from aram_backend.source_1404_rows import SourceLayoutError

# R1 (booklet 2.1): every statement route requires a server-side session; reads
# included. The only unauthenticated routes in the app are /health, /auth/login,
# /auth/launch and the one-time first-admin bootstrap.
router = APIRouter(
    prefix="/api/v1",
    tags=["statements"],
    dependencies=[Depends(require_launch), Depends(current_user)],
)


class CompanyIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=256)
    year: int = Field(gt=0)


class NoteIn(BaseModel):
    note_number: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=512)
    statement: str = Field(pattern="^(BS|IS|CF|EQ)$")
    section: str = Field(min_length=1, max_length=64)
    # R2: explicit control role. C-08 needs a retained-earnings note and C-10 a
    # cash note; neither is ever inferred from a title or note number.
    role: str | None = Field(default=None, pattern="^(retained_earnings|cash)$")


class MappingIn(BaseModel):
    account_code: str = Field(min_length=1, max_length=64)
    target_note_id: int
    mapping_type: str = Field(default="closing", max_length=32)


def _year_or_404(session: Session, year_id: int) -> FiscalYear:
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise HTTPException(status_code=404, detail="fiscal year not found")
    return year


def _note_config(statement: str, section: str, role: str | None) -> dict:
    config = {"statement": statement, "section": section}
    if role:
        config["role"] = role
    return config


class YearIn(BaseModel):
    year: int = Field(ge=1300, le=1600)


@router.post("/companies/{company_id}/years")
def create_year(company_id: int, body: YearIn, session: Session = Depends(get_session)) -> dict:
    """Add another fiscal year to a company (R2: C-05/C-14 need the prior year)."""
    if session.get(Company, company_id) is None:
        raise HTTPException(status_code=422, detail="شرکت یافت نشد")
    existing = session.scalar(
        select(FiscalYear).where(FiscalYear.company_id == company_id, FiscalYear.year == body.year)
    )
    if existing is not None:
        raise HTTPException(status_code=422, detail="این سال مالی قبلاً ثبت شده است")
    year = FiscalYear(company_id=company_id, year=body.year)
    session.add(year)
    session.commit()
    return {"year_id": year.id, "year": year.year, "status": year.status.value}


@router.get("/periods")
def list_periods(session: Session = Depends(get_session)) -> dict:
    """Reopen persisted work; same authenticated route for web and desktop."""
    rows = session.execute(select(FiscalYear, Company).join(Company, Company.id == FiscalYear.company_id).order_by(Company.id, FiscalYear.year.desc())).all()
    return {"periods": [{"company_id": company.id, "company_name": company.name,
                         "year_id": year.id, "year": year.year, "status": year.status.value}
                        for year, company in rows]}


@router.post("/companies")
def create_company(body: CompanyIn, session: Session = Depends(get_session)) -> dict:
    company = Company(code=body.code, name=body.name)
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=body.year)
    session.add(year)
    session.commit()
    return {
        "company_id": company.id,
        "year_id": year.id,
        "year": year.year,
        "status": year.status.value,
    }


@router.get("/years/{year_id}/ledger-template")
def ledger_template(year_id: int, sample: bool = False, session: Session = Depends(get_session)) -> StreamingResponse:
    from aram_backend.services.ledger_onboarding import ledger_workbook
    year = _year_or_404(session, year_id)
    data = ledger_workbook(year.year, sample)
    return StreamingResponse(iter([data]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="aram-ledger.xlsx"'})


@router.post("/years/{year_id}/ledger-preview")
def ledger_preview(year_id: int, file: UploadFile = File(...), session: Session = Depends(get_session)) -> dict:
    from aram_backend.services.ledger_onboarding import preview_ledger
    year = _year_or_404(session, year_id)
    try:
        return preview_ledger(file.file.read(), file.filename or "ledger.xlsx", year.year)
    except (LedgerParseError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/years/{year_id}/ledger")
def upload_ledger(
    year_id: int,
    strict: bool = Form(False),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> dict:
    year = _year_or_404(session, year_id)
    content = file.file.read()
    if strict:
        from aram_backend.services.ledger_onboarding import preview_ledger
        try:
            preview = preview_ledger(content, file.filename or "ledger.xlsx", year.year)
        except (LedgerParseError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not preview["can_import"]:
            raise HTTPException(status_code=422, detail=preview["errors"])
    store = SourceStore(get_settings().source_store_root)
    try:
        source = register_source_document(
            session,
            year_id=year_id,
            filename=file.filename or "ledger.xlsx",
            document_type="general_ledger",
            content=content,
            store=store,
        )
    except (SourceRegistrationError, SourceStoreError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    skipped: list[SkippedRow] = []
    try:
        records = [
            rec
            for rec in parse_ledger(
                content, file.filename or "ledger.xlsx", tolerant=True, skipped=skipped
            )
            if rec.source_year == year.year
        ]
    except LedgerParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    next_version = (
        session.scalar(
            select(func.max(LedgerBalance.import_version)).where(LedgerBalance.year_id == year_id)
        )
        or 0
    ) + 1
    try:
        count = import_ledger_balances(
            session,
            year_id=year_id,
            source_document_id=source.id,
            records=records,
            import_version=next_version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {
        "source_document_id": source.id,
        "file_hash": source.file_hash,
        "import_version": next_version,
        "accounts_imported": count,
        "rows_for_year": len(records),
        "skipped_rows": [{"row": s.row_number, "reason": s.reason} for s in skipped],
    }


@router.post("/years/{year_id}/notes")
def create_note(year_id: int, body: NoteIn, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    note = NoteDefinition(
        year_id=year_id,
        note_number=body.note_number,
        title=body.title,
        configuration_json=_note_config(body.statement, body.section, body.role),
    )
    session.add(note)
    session.commit()
    return {"note_id": note.id, "note_number": note.note_number}


@router.get("/years/{year_id}/notes")
def list_notes(year_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    notes = session.scalars(
        select(NoteDefinition)
        .where(NoteDefinition.year_id == year_id)
        .order_by(NoteDefinition.note_number)
    ).all()
    return {
        "notes": [
            {
                "note_id": n.id,
                "note_number": n.note_number,
                "title": n.title,
                "statement": (n.configuration_json or {}).get("statement", ""),
                "section": (n.configuration_json or {}).get("section", ""),
                "role": (n.configuration_json or {}).get("role"),
            }
            for n in notes
        ]
    }


@router.get("/years/{year_id}/mappings")
def list_mappings(year_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    rules = session.scalars(
        select(MappingRule).where(MappingRule.year_id == year_id).order_by(MappingRule.account_code)
    ).all()
    return {
        "mappings": [
            {
                "mapping_id": r.id,
                "account_code": r.account_code,
                "target_note_id": r.target_note_id,
                "mapping_type": r.mapping_type,
            }
            for r in rules
        ]
    }


@router.post("/years/{year_id}/mappings")
def create_mapping(year_id: int, body: MappingIn, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    note = session.get(NoteDefinition, body.target_note_id)
    if note is None or note.year_id != year_id:
        raise HTTPException(status_code=422, detail="target note not found in this year")
    rule = MappingRule(
        year_id=year_id,
        rule_key=f"{body.account_code}->{body.target_note_id}",
        account_code=body.account_code,
        target_note_id=body.target_note_id,
        mapping_type=body.mapping_type,
    )
    session.add(rule)
    session.commit()
    return {"mapping_id": rule.id, "account_code": rule.account_code}


@router.post("/years/{year_id}/statements/build")
def build(year_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    try:
        result = build_statements(session, year_id)
    except StatementBuildError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {
        "statements": [
            {"id": s.id, "type": s.statement_type.value, "version": s.version}
            for s in result.statements
        ],
        "unmapped_accounts": list(result.unmapped_accounts),
    }


@router.get("/years/{year_id}/statements")
def list_statements(year_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    return {
        "statements": collect_statement_presentation(session, year_id),
        "section_labels_fa": SECTION_LABELS_FA,
    }


_DEMO_FIXTURES = {
    "risk": "risk_notes_1404.json",
    "disclosure": "disclosure_notes_1404.json",
    "ppe": "ppe_subnotes_1404.json",
}


def _demo_inputs() -> OwnerGatedInputs:
    """TEST/DEMO inputs for the owner-gated notes, from the shipped golden fixtures.

    Labelled ``demo``: the caller asked for the demo window explicitly, and the
    payload carries the provenance so a printed view can never pass for a real
    document figure.
    """
    import json
    from pathlib import Path as _Path

    # backend/src/aram_backend/statement_api.py -> repo root is parents[3]; when the
    # package is installed editable the module still lives in the repository tree.
    root = _Path(__file__).resolve().parents[3] / "tests" / "golden" / "fixtures"
    blocks: dict[str, object] = {}
    if root.is_dir():
        for key, filename in _DEMO_FIXTURES.items():
            path = root / filename
            if not path.is_file():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if key == "risk":
                from aram_backend.domain.risk_notes import CreditRiskRow, MaturityRow

                blocks[key] = {
                    "maturity_rows": tuple(
                        MaturityRow(
                            label=str(r["label"]),
                            buckets=tuple(int(b) for b in r["buckets"]),
                            total_mr=int(r["total_mr"]),
                        )
                        for r in data.get("liquidity", {}).get("rows", [])
                    ),
                    "credit_rows": tuple(
                        CreditRiskRow(
                            code=str(r.get("code", "")),
                            name=str(r.get("name", "")),
                            total_mr=int(r["total_mr"]),
                            past_due_mr=int(r.get("past_due_mr", 0)),
                            impairment_mr=int(r.get("impairment_mr", 0)),
                        )
                        for r in data.get("credit_risk", {}).get("rows", [])
                    ),
                }
            if key == "disclosure":
                from aram_backend.domain.disclosure_notes import HeadcountRow, TaxDisputeRow

                blocks[key] = {
                    "headcount_rows": tuple(
                        HeadcountRow(
                            label=str(r["label"]),
                            current=int(r["current"]),
                            prior=int(r["prior"]),
                        )
                        for r in data.get("headcount", {}).get("rows", [])
                    ),
                    "tax_rows": tuple(
                        TaxDisputeRow(
                            year=str(r["year"]),
                            components=tuple(int(c) for c in r["components"]),
                            total_mr=int(r["total_mr"]),
                        )
                        for r in data.get("tax_disputes", {}).get("rows", [])
                    ),
                }
            if key == "ppe":
                from aram_backend.domain.ppe_subnotes import OwnershipRow, WarehouseRegion

                warehouse = data.get("warehouse", {})
                blocks[key] = {
                    "regions": tuple(
                        WarehouseRegion(
                            code=str(r["code"]),
                            label=str(r["label"]),
                            current=int(r["current"]),
                            prior=int(r["prior"]),
                        )
                        for r in warehouse.get("regions", [])
                    ),
                    "transit_current": int(warehouse.get("transit_current", 0)),
                    "transit_prior": int(warehouse.get("transit_prior", 0)),
                    "ownership_rows": tuple(
                        OwnershipRow(
                            label=str(r["label"]),
                            current=float(r["current"]),
                            prior=float(r["prior"]),
                        )
                        for r in data.get("ownership", {}).get("rows", [])
                    ),
                }
    return OwnerGatedInputs(provenance="demo", **blocks)  # type: ignore[arg-type]


@router.get("/years/{year_id}/analysis")
def analysis_views(
    year_id: int,
    keys: str = "cashflow,equity",
    demo: bool = False,
    session: Session = Depends(get_session),
) -> dict:
    """Analysed statements as a read-only view (F1-02).

    Returns one entry per requested analysis. Without documented owner inputs the
    engines cannot run, so an entry is reported ``available: false`` with a reason
    — never as a zero figure (missing is not zero, §8 rule 13).

    Owner-gated notes (risk/disclosure/PPE/…) can only be shown in a demo window:
    ``demo=true`` supplies the shipped TEST/DEMO fixtures and every payload carries
    its provenance. The default is the honest empty state, never a fabricated note.
    """
    _year_or_404(session, year_id)
    requested = tuple(k.strip() for k in keys.split(",") if k.strip())
    owner_gated = _demo_inputs() if demo and any(k in OWNER_GATED_KEYS for k in requested) else None
    try:
        views = build_analysis_views(session, year_id, keys=requested, owner_gated=owner_gated)
    except AnalysisViewError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "year_id": year_id,
        "views": [
            {
                "key": view.key,
                "available": view.available,
                "reason": view.reason,
                "identity_ok": view.identity_ok,
                "payload": view.payload,
            }
            for view in views
        ],
    }


@router.get("/years/{year_id}/statements/export")
def export_statements(
    year_id: int, format: str = "xlsx", session: Session = Depends(get_session)
) -> StreamingResponse:
    _year_or_404(session, year_id)
    try:
        if format == "json":
            data = export_statements_json_bytes(session, year_id)
            media = "application/json"
            ext = "json"
        elif format == "xlsx":
            data = export_statements_workbook(session, year_id)
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ext = "xlsx"
        elif format == "xlsx-print":
            data = export_statements_word_ready(session, year_id)
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ext = "xlsx"
        elif format == "pdf":
            data = render_pdf(collect_export(session, year_id))
            media = "application/pdf"
            ext = "pdf"
        elif format == "docx":
            data = render_word(collect_export(session, year_id))
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        else:
            raise HTTPException(
                status_code=422,
                detail="format must be 'xlsx', 'xlsx-print', 'json', 'docx', or 'pdf'",
            )
    except (StatementExportError, PrintRenderError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return StreamingResponse(
        iter([data]),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="aram-statements-{year_id}.{ext}"'},
    )


@router.get("/statement-lines/{line_id}/drilldown")
def line_drilldown(line_id: int, session: Session = Depends(get_session)) -> dict:
    try:
        return drill_down(session, line_id)
    except StatementBuildError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/years/{year_id}/preflight")
def preflight(year_id: int, session: Session = Depends(get_session)) -> dict:
    """All 15 controls (R2). An unrun ERROR control blocks approval and says why."""
    year = _year_or_404(session, year_id)
    results = run_controls(
        load_rows(session, year_id),
        load_mappings(session, year_id),
        build_control_context(session, year_id),
    )
    return {
        "year": year.year,
        "can_approve": all(r.passed for r in results if r.severity == "ERROR"),
        "controls": [
            {
                "code": r.code,
                "severity": r.severity,
                "passed": r.passed,
                "ran": r.ran,
                "message_fa": r.message_fa,
            }
            for r in results
        ],
    }


# ----------------------------------------------------------- Phase 2: mapping I/O
@router.post("/years/{year_id}/official-comparison")
def official_comparison(
    year_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> dict:
    """Compare the **built** statements with an uploaded official workbook (R3).

    The workbook is parsed in memory; nothing is written to the source store and
    no stored figure is changed. The result also feeds control C-13.
    """
    year = _year_or_404(session, year_id)
    report = compare_built_statements(session, year_id, file.file.read(), year.year)
    return {
        "year": year.year,
        "counts": report.counts(),
        "deltas": [
            {
                "statement": d.statement,
                "note": d.note,
                "built_million": d.built_million,
                "official_million": d.official_million,
                "delta": d.delta,
                "match": d.match,
                "status": d.status,
                "official_cell": d.official_cell,
                "accounts": [
                    {
                        "account_code": a.account_code,
                        "account_name": a.account_name,
                        "million_rounded": a.million_rounded,
                        "source_rows": a.source_rows,
                    }
                    for a in d.accounts
                ],
            }
            for d in report.deltas
        ],
    }


@router.get("/years/{year_id}/mappings/export")
def export_mappings(year_id: int, session: Session = Depends(get_session)) -> StreamingResponse:
    _year_or_404(session, year_id)
    data = export_mappings_workbook(session, year_id)
    return StreamingResponse(
        iter([data]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="aram-mappings-{year_id}.xlsx"'},
    )


@router.get("/reference-catalog")
def get_reference_catalog() -> dict:
    from aram_backend.services.reference_catalog import reference_catalog

    return reference_catalog()


@router.get("/reference-catalog/export")
def export_reference_catalog() -> StreamingResponse:
    from aram_backend.services.reference_catalog import reference_workbook

    return StreamingResponse(iter([reference_workbook()]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="aram-reference-topics.xlsx"'})


@router.get("/years/{year_id}/mapping-template")
def mapping_template(year_id: int, sample: bool = False, session: Session = Depends(get_session)) -> StreamingResponse:
    from aram_backend.services.mapping_onboarding import mapping_workbook

    data = mapping_workbook(_year_or_404(session, year_id), sample)
    return StreamingResponse(iter([data]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="aram-mappings.xlsx"'})


@router.post("/years/{year_id}/mappings/preview")
def mapping_preview(year_id: int, file: UploadFile = File(...), session: Session = Depends(get_session)) -> dict:
    from aram_backend.services.mapping_onboarding import preview_mappings

    try:
        result = preview_mappings(session, _year_or_404(session, year_id), file.file.read())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result.pop("_all_rows")
    return result


@router.post("/years/{year_id}/mappings/import-strict")
def mapping_import_strict(year_id: int, file: UploadFile = File(...), session: Session = Depends(get_session)) -> dict:
    from aram_backend.services.mapping_onboarding import import_mappings_strict

    year = _year_or_404(session, year_id)
    try:
        result = import_mappings_strict(session, year, file.file.read())
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return result


@router.post("/years/{year_id}/mappings/import")
def import_mappings(
    year_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> dict:
    _year_or_404(session, year_id)
    content = file.file.read()
    try:
        result = import_mappings_workbook(session, year_id, content)
    except MappingImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {
        "created": result.created,
        "notes_created": result.notes_created,
        "errors": result.errors,
    }


@router.get("/years/{year_id}/unknown-accounts")
def unknown_queue(year_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    queue = unknown_accounts(session, year_id)
    return {"count": len(queue), "accounts": queue}


class CarryForwardIn(BaseModel):
    from_year_id: int


@router.post("/years/{year_id}/mappings/carry-forward")
def carry_forward(
    year_id: int, body: CarryForwardIn, session: Session = Depends(get_session)
) -> dict:
    _year_or_404(session, year_id)
    try:
        result = carry_forward_mappings(session, body.from_year_id, year_id)
    except CarryForwardError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return {"notes_created": result.notes_created, "mappings_created": result.mappings_created}


@router.post("/years/{year_id}/approve")
def approve(
    year_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict:
    # R1 (booklet 2.1): approval always requires an authenticated reviewer/admin.
    # The former "no users yet -> allowed" shortcut is removed: with zero users
    # there is no identity, so approval is impossible (401 from current_user).
    # The role gate runs before the existence check so it can never be skipped.
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.REVIEWER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    _year_or_404(session, year_id)
    try:
        result = approve_year(session, year_id, actor=user.username)
    except AuditedApprovalRefusal as exc:
        # Only the explicit audited refusal is committed, never arbitrary errors.
        session.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ApprovalError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not result.approved:
        # The refused decision is itself audited (R2), so it must be committed.
        session.commit()
        return {
            "approved": False,
            "blocking": [
                {"code": r.code, "message_fa": r.message_fa, "ran": r.ran} for r in result.blocking
            ],
        }
    session.commit()
    return {"approved": True, "status": "Approved"}


# ----------------------------------------------------------- Phase 3: note engine
class NoteRowIn(BaseModel):
    row_order: int = Field(ge=0)
    label: str = Field(min_length=1, max_length=512)
    formula_logic: str | None = Field(default=None, max_length=2000)


@router.post("/years/{year_id}/notes/{note_id}/rows")
def create_note_row(
    year_id: int, note_id: int, body: NoteRowIn, session: Session = Depends(get_session)
) -> dict:
    _year_or_404(session, year_id)
    note = session.get(NoteDefinition, note_id)
    if note is None or note.year_id != year_id:
        raise HTTPException(status_code=404, detail="note not found in this year")
    if body.formula_logic:
        from aram_backend.domain.formula import FormulaError, parse_formula

        try:
            parse_formula(body.formula_logic)
        except FormulaError as exc:
            raise HTTPException(status_code=422, detail=f"invalid formula: {exc}") from exc
    row = NoteRow(
        note_id=note_id,
        row_order=body.row_order,
        label=body.label,
        formula_logic=body.formula_logic,
    )
    session.add(row)
    session.commit()
    return {"row_id": row.id, "row_order": row.row_order}


@router.get("/notes/{note_id}/rows")
def list_note_rows(note_id: int, session: Session = Depends(get_session)) -> dict:
    note = session.get(NoteDefinition, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="note not found")
    rows = sorted(note.rows, key=lambda r: r.row_order)
    return {
        "note_id": note.id,
        "rows": [
            {"row_order": r.row_order, "label": r.label, "formula_logic": r.formula_logic}
            for r in rows
        ],
    }


@router.get("/notes/{note_id}/evaluate")
def evaluate_note_endpoint(note_id: int, session: Session = Depends(get_session)) -> dict:
    try:
        return evaluate_note(session, note_id)
    except NoteEngineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ------------------------------------------------- Phase 5: editable notes/mappings
def _commit_guarded(session: Session) -> None:
    """Commit, translating the D-07 immutability guard into HTTP 409."""
    try:
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _note_in_year(session: Session, year_id: int, note_id: int) -> NoteDefinition:
    note = session.get(NoteDefinition, note_id)
    if note is None or note.year_id != year_id:
        raise HTTPException(status_code=404, detail="note not found in this year")
    return note


class NoteUpdate(BaseModel):
    note_number: str | None = Field(default=None, min_length=1, max_length=32)
    title: str | None = Field(default=None, min_length=1, max_length=512)
    statement: str | None = Field(default=None, pattern="^(BS|IS|CF|EQ)$")
    section: str | None = Field(default=None, min_length=1, max_length=64)
    role: str | None = Field(default=None, pattern="^(retained_earnings|cash)$")


@router.put("/years/{year_id}/notes/{note_id}")
def update_note(
    year_id: int, note_id: int, body: NoteUpdate, session: Session = Depends(get_session)
) -> dict:
    _year_or_404(session, year_id)
    note = _note_in_year(session, year_id, note_id)
    if body.note_number is not None:
        note.note_number = body.note_number
    if body.title is not None:
        note.title = body.title
    config = dict(note.configuration_json or {})
    if body.statement is not None:
        config["statement"] = body.statement
    if body.section is not None:
        config["section"] = body.section
    if body.role is not None:
        config["role"] = body.role
    note.configuration_json = config
    _commit_guarded(session)
    return {"note_id": note.id, "note_number": note.note_number, "title": note.title}


@router.delete("/years/{year_id}/notes/{note_id}")
def delete_note(year_id: int, note_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    note = _note_in_year(session, year_id, note_id)
    referencing_mappings = session.scalar(
        select(func.count(MappingRule.id)).where(MappingRule.target_note_id == note_id)
    )
    referencing_lines = session.scalar(
        select(func.count(StatementLine.id)).where(StatementLine.target_note_id == note_id)
    )
    if referencing_mappings or referencing_lines:
        raise HTTPException(
            status_code=409,
            detail="note is referenced by mappings or statement lines; remove those first",
        )
    session.delete(note)  # NoteRow rows cascade
    _commit_guarded(session)
    return {"deleted": note_id}


class MappingUpdate(BaseModel):
    target_note_id: int | None = None
    mapping_type: str | None = Field(default=None, max_length=32)


@router.put("/years/{year_id}/mappings/{mapping_id}")
def update_mapping(
    year_id: int, mapping_id: int, body: MappingUpdate, session: Session = Depends(get_session)
) -> dict:
    _year_or_404(session, year_id)
    rule = session.get(MappingRule, mapping_id)
    if rule is None or rule.year_id != year_id:
        raise HTTPException(status_code=404, detail="mapping not found in this year")
    if body.target_note_id is not None:
        _note_in_year(session, year_id, body.target_note_id)
        rule.target_note_id = body.target_note_id
    if body.mapping_type is not None:
        rule.mapping_type = body.mapping_type
    _commit_guarded(session)
    return {"mapping_id": rule.id, "account_code": rule.account_code}


@router.delete("/years/{year_id}/mappings/{mapping_id}")
def delete_mapping(year_id: int, mapping_id: int, session: Session = Depends(get_session)) -> dict:
    _year_or_404(session, year_id)
    rule = session.get(MappingRule, mapping_id)
    if rule is None or rule.year_id != year_id:
        raise HTTPException(status_code=404, detail="mapping not found in this year")
    session.delete(rule)
    _commit_guarded(session)
    return {"deleted": mapping_id}


class NoteRowUpdate(BaseModel):
    row_order: int | None = Field(default=None, ge=0)
    label: str | None = Field(default=None, min_length=1, max_length=512)
    formula_logic: str | None = Field(default=None, max_length=2000)


@router.put("/years/{year_id}/notes/{note_id}/rows/{row_id}")
def update_note_row(
    year_id: int,
    note_id: int,
    row_id: int,
    body: NoteRowUpdate,
    session: Session = Depends(get_session),
) -> dict:
    _year_or_404(session, year_id)
    _note_in_year(session, year_id, note_id)
    row = session.get(NoteRow, row_id)
    if row is None or row.note_id != note_id:
        raise HTTPException(status_code=404, detail="note row not found")
    if body.formula_logic:
        from aram_backend.domain.formula import FormulaError, parse_formula

        try:
            parse_formula(body.formula_logic)
        except FormulaError as exc:
            raise HTTPException(status_code=422, detail=f"invalid formula: {exc}") from exc
    if body.row_order is not None:
        row.row_order = body.row_order
    if body.label is not None:
        row.label = body.label
    if body.formula_logic is not None:
        row.formula_logic = body.formula_logic
    _commit_guarded(session)
    return {"row_id": row.id, "row_order": row.row_order}


@router.delete("/years/{year_id}/notes/{note_id}/rows/{row_id}")
def delete_note_row(
    year_id: int, note_id: int, row_id: int, session: Session = Depends(get_session)
) -> dict:
    _year_or_404(session, year_id)
    _note_in_year(session, year_id, note_id)
    row = session.get(NoteRow, row_id)
    if row is None or row.note_id != note_id:
        raise HTTPException(status_code=404, detail="note row not found")
    session.delete(row)
    _commit_guarded(session)
    return {"deleted": row_id}

@router.post("/years/{year_id}/mapping-source/preview")
def preview_mapping_source_upload(
    year_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    content = file.file.read(MAX_MAPPING_SOURCE_BYTES + 1)
    if len(content) > MAX_MAPPING_SOURCE_BYTES:
        raise HTTPException(status_code=413, detail="mapping workbook exceeds the upload limit")
    try:
        result = preview_mapping_source(
            session,
            year_id=year_id,
            user=user,
            filename=file.filename or "",
            content=content,
        )
        session.commit()
        return result
    except MappingSourceParseError as exc:
        session.rollback()
        raise HTTPException(
            status_code=422,
            detail={
                "sheet": exc.sheet,
                "row": exc.row,
                "column": exc.column,
                "reason": str(exc),
            },
        ) from exc
    except MappingSourceError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/years/{year_id}/mapping-source/confirm")
def confirm_mapping_source_upload(
    year_id: int,
    file: UploadFile = File(...),
    preview_id: str = Form(...),
    file_sha256: str = Form(...),
    request_key: str = Form(...),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    content = file.file.read(MAX_MAPPING_SOURCE_BYTES + 1)
    if len(content) > MAX_MAPPING_SOURCE_BYTES:
        raise HTTPException(status_code=413, detail="mapping workbook exceeds the upload limit")
    try:
        result = confirm_mapping_source(
            session,
            year_id=year_id,
            user=user,
            preview_id=preview_id,
            file_sha256=file_sha256,
            request_key=request_key,
            filename=file.filename or "",
            content=content,
            store=SourceStore(get_settings().source_store_root),
        )
        session.commit()
        return result
    except MappingSourceParseError as exc:
        session.rollback()
        raise HTTPException(
            status_code=422,
            detail={
                "sheet": exc.sheet,
                "row": exc.row,
                "column": exc.column,
                "reason": str(exc),
            },
        ) from exc
    except MappingSourceError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/years/{year_id}/ledger-source/preview")
def preview_ledger_source_upload(
    year_id: int,
    mapping_version_id: int = Form(...),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    content = file.file.read(MAX_SOURCE_LEDGER_BYTES + 1)
    if len(content) > MAX_SOURCE_LEDGER_BYTES:
        raise HTTPException(status_code=413, detail="ledger workbook exceeds the upload limit")
    try:
        result = preview_source_ledger(
            session,
            year_id=year_id,
            user=user,
            filename=file.filename or "",
            content=content,
            mapping_version_id=mapping_version_id,
        )
        session.commit()
        return result
    except SourceLayoutError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LedgerSourceError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/years/{year_id}/ledger-source/confirm")
def confirm_ledger_source_upload(
    year_id: int,
    file: UploadFile = File(...),
    preview_id: str = Form(...),
    file_sha256: str = Form(...),
    mapping_version_id: int = Form(...),
    request_key: str = Form(...),
    acknowledge_warnings: bool = Form(False),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    content = file.file.read(MAX_SOURCE_LEDGER_BYTES + 1)
    if len(content) > MAX_SOURCE_LEDGER_BYTES:
        raise HTTPException(status_code=413, detail="ledger workbook exceeds the upload limit")
    try:
        result = confirm_source_ledger(
            session,
            year_id=year_id,
            user=user,
            filename=file.filename or "",
            content=content,
            preview_id=preview_id,
            file_sha256=file_sha256,
            mapping_version_id=mapping_version_id,
            request_key=request_key,
            acknowledge_warnings=acknowledge_warnings,
            store=SourceStore(get_settings().source_store_root),
        )
        session.commit()
        return result
    except SourceLayoutError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LedgerSourceConflict as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LedgerSourceError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SourceRegistrationError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/years/{year_id}/ledger-source/versions")
def get_ledger_source_versions(
    year_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> list[dict]:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return list_ledger_source_versions(session, year_id=year_id)


@router.get("/years/{year_id}/mapping-source/versions")
def get_mapping_source_versions(
    year_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> list[dict]:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return list_mapping_source_versions(session, year_id=year_id)


@router.get("/years/{year_id}/ledger-source/versions/{version_id}/rows")
def get_ledger_source_rows(
    year_id: int,
    version_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    account: str = Query("", max_length=128),
    status: str = Query("", pattern="^(|matched|incomplete|unmatched|ambiguous)$"),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    try:
        return list_ledger_source_rows(
            session, year_id=year_id, version_id=version_id, offset=offset, limit=limit,
            account=account, status=status,
        )
    except LedgerSourceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class PartialTransferRequest(BaseModel):
    destination_mapping_entry_id: int = Field(strict=True, gt=0)
    amount_rial: int = Field(gt=0, le=2**63 - 1)
    request_key: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=2000)
    evidence: str = Field(min_length=1, max_length=2000)

    @field_validator("amount_rial", mode="before")
    @classmethod
    def parse_exact_rial(cls, value: object) -> int:
        if type(value) is int:
            return value
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            return int(value)
        raise ValueError("amount_rial must be an exact integer or decimal string")


@router.post(
    "/years/{year_id}/ledger-source/versions/{version_id}/rows/{ledger_balance_id}/transfers"
)
def create_ledger_balance_transfer(
    year_id: int,
    version_id: int,
    ledger_balance_id: int,
    payload: PartialTransferRequest,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    try:
        result = create_partial_transfer(
            session,
            year_id=year_id,
            version_id=version_id,
            ledger_balance_id=ledger_balance_id,
            destination_mapping_entry_id=payload.destination_mapping_entry_id,
            amount_rial=payload.amount_rial,
            request_key=payload.request_key,
            reason=payload.reason,
            evidence=payload.evidence,
            user=user,
        )
        session.commit()
        return result
    except PartialTransferConflict as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PartialTransferError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="ثبت هم‌زمان یا یکی از دو طرف انتقال با کنترل پایگاه داده تعارض داشت.",
        ) from exc


@router.get(
    "/years/{year_id}/ledger-source/versions/{version_id}/rows/{ledger_balance_id}/transfers"
)
def get_ledger_balance_transfers(
    year_id: int,
    version_id: int,
    ledger_balance_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    try:
        return list_partial_transfers(
            session,
            year_id=year_id,
            version_id=version_id,
            ledger_balance_id=ledger_balance_id,
        )
    except PartialTransferError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/years/{year_id}/mapping-source/versions/{mapping_version_id}/entries")
def get_mapping_source_entries(
    year_id: int,
    mapping_version_id: int,
    q: str = Query("", max_length=128),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _year_or_404(session, year_id)
    try:
        ensure_role(user, {UserRole.ADMIN, UserRole.PREPARER, UserRole.REVIEWER})
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    try:
        return list_mapping_destinations(
            session,
            year_id=year_id,
            mapping_version_id=mapping_version_id,
            query=q,
            offset=offset,
            limit=limit,
        )
    except PartialTransferError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
