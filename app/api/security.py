"""Optional API-key authentication for the REST API.

Authentication is opt-in so local development keeps working unchanged: when ``API_KEY`` is empty every
route is open (and a warning is logged at startup); once ``API_KEY`` is set, clients must send it in the
``X-API-Key`` header. ``/health`` stays public so load balancers can probe the service.
"""

import secrets
from typing import Optional

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import settings

_api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="API key required when the server is configured with API_KEY",
)


def require_api_key(provided_key: Optional[str] = Security(_api_key_header)) -> None:
    """FastAPI dependency rejecting requests without the configured API key (401)."""
    expected_key = settings.API_KEY
    if not expected_key:
        return  # authentication disabled

    # Constant-time comparison so response timing does not reveal the key
    if provided_key is None or not secrets.compare_digest(provided_key.encode("utf-8"), expected_key.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
