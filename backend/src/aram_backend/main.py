from fastapi import APIRouter, Depends, FastAPI

from aram_backend import __version__
from aram_backend.admin_api import launch_router
from aram_backend.admin_api import public_router as auth_router
from aram_backend.admin_api import router as admin_router
from aram_backend.auth import current_user, require_launch
from aram_backend.config import get_settings
from aram_backend.models import FiscalYearStatus, StatementType
from aram_backend.schemas import EntityDescriptor, EnumCatalog, HealthResponse, SchemaCatalog
from aram_backend.statement_api import router as statement_router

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
    return SchemaCatalog(entities=[
        EntityDescriptor(name="Company", table="companies", purpose="Legal/reporting entity"),
        EntityDescriptor(name="FiscalYear", table="fiscal_years", purpose="Isolated approval and lock boundary"),
        EntityDescriptor(name="SourceDocument", table="source_documents", purpose="Immutable source metadata"),
        EntityDescriptor(name="AccountVersion", table="account_versions", purpose="Year-specific account versions"),
        EntityDescriptor(name="MappingRule", table="mapping_rules", purpose="Versioned note mapping proposals/rules"),
        EntityDescriptor(name="NoteDefinition", table="note_definitions", purpose="Versioned disclosure definitions"),
        EntityDescriptor(name="NoteRow", table="note_rows", purpose="Ordered disclosure rows"),
        EntityDescriptor(name="FinancialStatement", table="financial_statements", purpose="Versioned primary statements"),
        EntityDescriptor(name="StatementLine", table="statement_lines", purpose="Ordered statement lines"),
    ])


@schema_router.get("/enums", response_model=EnumCatalog)
def schema_enums() -> EnumCatalog:
    return EnumCatalog(
        fiscal_year_statuses=[item.value for item in FiscalYearStatus],
        statement_types=[item.value for item in StatementType],
    )


app.include_router(schema_router)
