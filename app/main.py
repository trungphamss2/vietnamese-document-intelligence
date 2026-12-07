"""FastAPI application entrypoint for Vietnamese Document Intelligence Platform."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app.api.routes import documents, indexing, jobs, rag
from app.api.security import require_api_key
from app.api.static_files import NoCacheStaticFiles
from app.core.config import settings
from app.core.exceptions import DocumentParserException
from app.core.metrics import MetricsMiddleware, render_latest
from app.schemas.document import HealthResponse
from app.services import index_jobs
from app.services.warmup import start_background_preload

logger = logging.getLogger(__name__)

# uvicorn configures only its own loggers: give the application's loggers a level and, when nothing else
# configured logging, a console handler, so preload, indexing-job and error messages reach the console.
logging.getLogger("app").setLevel(settings.LOG_LEVEL.upper())
if not logging.getLogger().handlers:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the question-path models now, in the background, instead of during the first question (~70 s)
    if settings.PRELOAD_MODELS_ON_STARTUP:
        start_background_preload()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# CORS: the API authenticates with an X-API-Key header, not cookies, so credentials are never allowed
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOW_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prometheus request metrics (M08); does nothing when METRICS_ENABLED is off
app.add_middleware(MetricsMiddleware)

# Register API routes (all protected by the optional API key; /health below stays public)
_protected = [Depends(require_api_key)]
app.include_router(documents.router, dependencies=_protected)
app.include_router(indexing.router, dependencies=_protected)
app.include_router(jobs.router, dependencies=_protected)
app.include_router(rag.router, dependencies=_protected)

# Web UI (M09): static page that calls the API above with the user's X-API-Key. The page holds no data,
# so it is public; every request it makes goes through require_api_key.
_WEB_UI_DIR = Path(__file__).resolve().parent / "web"
# no-cache: browsers revalidate the files on each load, so a UI change never mixes new HTML with old CSS.
app.mount("/ui", NoCacheStaticFiles(directory=_WEB_UI_DIR, html=True), name="web-ui")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Send browsers to the web UI."""
    return RedirectResponse(url="/ui/")


if not settings.API_KEY:
    logger.warning(
        "API_KEY is not set: authentication is DISABLED and anyone who can reach this server can index, "
        "search and delete documents and spend the configured LLM key. Set API_KEY before exposing it."
    )


@app.exception_handler(DocumentParserException)
async def domain_error_handler(request: Request, exc: DocumentParserException) -> JSONResponse:
    """Turn any domain error a route did not map itself (embedding, Qdrant, BM25, ...) into a clean 500.

    Without this, a failure raised inside a dependency (e.g. Qdrant unreachable) would surface as a
    raw stack trace.
    """
    logger.error("Unhandled domain error on %s %s: %s", request.method, request.url.path, exc.message)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": exc.message},
    )


@app.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    tags=["System"],
    summary="Health check",
    description="Returns the current operational status of the service.",
)
async def health_check() -> HealthResponse:
    """Service health verification endpoint."""
    return HealthResponse(
        status="healthy",
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
    )


@app.get(
    "/metrics",
    tags=["System"],
    summary="Prometheus metrics",
    description="Request counts and latency by route, and background indexing jobs, in the Prometheus text "
    "format. Needs the API key when one is set; answers 404 when METRICS_ENABLED is off.",
    dependencies=_protected,
    response_class=Response,
)
def prometheus_metrics() -> Response:
    if not settings.METRICS_ENABLED:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": "Not Found"})
    manager = index_jobs.current_manager()  # never create the job manager just to report on it
    body, content_type = render_latest(manager.pending_count() if manager else 0)
    return Response(content=body, media_type=content_type)
