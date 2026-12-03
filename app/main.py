"""FastAPI application entrypoint for Vietnamese Document Intelligence Platform."""

import logging

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import documents, indexing, rag
from app.api.security import require_api_key
from app.core.config import settings
from app.core.exceptions import DocumentParserException
from app.schemas.document import HealthResponse

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# CORS: the API authenticates with an X-API-Key header, not cookies, so credentials are never allowed
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOW_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routes (all protected by the optional API key; /health below stays public)
_protected = [Depends(require_api_key)]
app.include_router(documents.router, dependencies=_protected)
app.include_router(indexing.router, dependencies=_protected)
app.include_router(rag.router, dependencies=_protected)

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
