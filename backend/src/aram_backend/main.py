from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from aram_backend import __version__
from aram_backend.admin_api import launch_router
from aram_backend.admin_api import public_router as auth_router
from aram_backend.admin_api import router as admin_router
from aram_backend.auth import current_user, require_launch
from aram_backend.config import get_settings
from aram_backend.models import FiscalYearStatus, ProtectedYearError, StatementType
from aram_backend.pilot_v02_api import router as pilot_v02_router
from aram_backend.schemas import EntityDescriptor, EnumCatalog, HealthResponse, SchemaCatalog
from aram_backend.services.workspace_sealing import WorkspaceSealedError
from aram_backend.statement_api import router as statement_router
from aram_backend.workspace_api import router as workspace_router
from aram_backend.workspace_fence import MESSAGE as WORKSPACE_SEALED
from aram_backend.workspace_workbook_api import router as workbook_router

settings = get_settings()
# R1 (booklet 2.1): the legacy in-memory pilot workbench is no longer part of the
# app — neither its 17 routes, nor /pilot, nor the HTML once served at "/". The
# interactive schema browsers are disabled too: every route except /health,
# /auth/login, /auth/launch and the one-time bootstrap now requires a session.
app = FastAPI(
    title=settings.app_name,
    version=__version__,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(launch_router)
app.include_router(auth_router)
app.include_router(statement_router)
app.include_router(admin_router)

app.include_router(workspace_router)
app.include_router(workbook_router)
app.include_router(pilot_v02_router)


@app.exception_handler(WorkspaceSealedError)
def _workspace_sealed_handler(request: Request, exc: WorkspaceSealedError) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": "ویرایش قدیمی این سال بسته شده است؛ از ویرایشگر نسخه‌دار استفاده کنید.",
            "code": "workspace_legacy_sealed",
        },
    )


@app.exception_handler(ProtectedYearError)
def _protected_year_handler(request: Request, exc: ProtectedYearError) -> JSONResponse:
    return JSONResponse(
        status_code=409, content={"detail": str(exc), "code": "fiscal_year_protected"}
    )


@app.exception_handler(DBAPIError)
def _workspace_database_handler(request: Request, exc: DBAPIError) -> JSONResponse:
    # Match only the database's primary trigger message, never SQL/parameters
    # or arbitrary constraint failures. Preserve unrelated failure semantics.
    primary = getattr(getattr(exc.orig, "diag", None), "message_primary", None)
    from aram_backend.approval_guard import PROTECTED_MESSAGE

    message = primary if primary is not None else str(exc.orig)
    if message == PROTECTED_MESSAGE:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "دوره تأییدشده یا قفل‌شده است؛ تغییر ورودی مجاز نیست (approved/locked).",
                "code": "fiscal_year_protected",
            },
        )
    if message != WORKSPACE_SEALED:
        raise exc
    return _workspace_sealed_handler(request, WorkspaceSealedError(WORKSPACE_SEALED))


def _strip_surrogates(value: Any) -> Any:
    """Drop lone surrogates so a validation-error response is always encodable.

    FastAPI's default 422 echoes the rejected input; a lone surrogate (e.g. from a
    malformed-Unicode password, PR #92) cannot be encoded to UTF-8 and would turn
    the 422 into a 500. Remove them from any string echoed back.
    """
    if isinstance(value, str):
        return value.encode("utf-8", "ignore").decode("utf-8")
    if isinstance(value, dict):
        return {key: _strip_surrogates(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_strip_surrogates(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
def _validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Fail closed (422) on malformed request input — including lone-surrogate
    # strings — without echoing unencodable data that would raise a 500.
    return JSONResponse(
        status_code=422,
        content={"detail": _strip_surrogates(jsonable_encoder(exc.errors()))},
    )


schema_router = APIRouter(
    prefix="/api/v1/schema",
    tags=["schema"],
    dependencies=[Depends(require_launch), Depends(current_user)],
)


@app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name, version=__version__)


@schema_router.get("/entities", response_model=SchemaCatalog)
def schema_entities() -> SchemaCatalog:
    return SchemaCatalog(
        entities=[
            EntityDescriptor(name="Company", table="companies", purpose="Legal/reporting entity"),
            EntityDescriptor(
                name="FiscalYear",
                table="fiscal_years",
                purpose="Isolated approval and lock boundary",
            ),
            EntityDescriptor(
                name="SourceDocument", table="source_documents", purpose="Immutable source metadata"
            ),
            EntityDescriptor(
                name="AccountVersion",
                table="account_versions",
                purpose="Year-specific account versions",
            ),
            EntityDescriptor(
                name="MappingRule",
                table="mapping_rules",
                purpose="Versioned note mapping proposals/rules",
            ),
            EntityDescriptor(
                name="NoteDefinition",
                table="note_definitions",
                purpose="Versioned disclosure definitions",
            ),
            EntityDescriptor(name="NoteRow", table="note_rows", purpose="Ordered disclosure rows"),
            EntityDescriptor(
                name="FinancialStatement",
                table="financial_statements",
                purpose="Versioned primary statements",
            ),
            EntityDescriptor(
                name="StatementLine", table="statement_lines", purpose="Ordered statement lines"
            ),
        ]
    )


@schema_router.get("/enums", response_model=EnumCatalog)
def schema_enums() -> EnumCatalog:
    return EnumCatalog(
        fiscal_year_statuses=[item.value for item in FiscalYearStatus],
        statement_types=[item.value for item in StatementType],
    )


app.include_router(schema_router)
