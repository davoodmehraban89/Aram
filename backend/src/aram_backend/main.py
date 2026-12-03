from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from aram_backend import __version__
from aram_backend.admin_api import router as admin_router
from aram_backend.config import get_settings
from aram_backend.models import FiscalYearStatus, StatementType
from aram_backend.pilot_api import router as pilot_router
from aram_backend.schemas import EntityDescriptor, EnumCatalog, HealthResponse, SchemaCatalog
from aram_backend.statement_api import router as statement_router

settings = get_settings()
app = FastAPI(title=settings.app_name, version=__version__)
app.include_router(pilot_router)
app.include_router(statement_router)
app.include_router(admin_router)
app.mount(
    "/pilot",
    StaticFiles(directory=Path(__file__).parent / "static" / "pilot", html=True),
    name="pilot-workbench",
)


@app.get("/", include_in_schema=False)
def root() -> HTMLResponse:
    """Serve the workbench directly at the root (no redirect, proxy-safe)."""
    page = Path(__file__).parent / "static" / "pilot" / "index.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))


@app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name, version=__version__)


@app.get("/api/v1/schema/entities", response_model=SchemaCatalog, tags=["schema"])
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


@app.get("/api/v1/schema/enums", response_model=EnumCatalog, tags=["schema"])
def schema_enums() -> EnumCatalog:
    return EnumCatalog(
        fiscal_year_statuses=[item.value for item in FiscalYearStatus],
        statement_types=[item.value for item in StatementType],
    )

