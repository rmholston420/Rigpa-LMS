"""
rigpa.core.auth.middleware — Starlette JWT authentication middleware.

All routes are protected by default. Add a path to ``PUBLIC_PATHS``
or prefix it with ``/api/v1/auth/`` to bypass token validation.
"""

from __future__ import annotations

import structlog
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from jose import JWTError
from starlette.middleware.base import BaseHTTPMiddleware

from rigpa.core.auth.jwt import decode_token

log = structlog.get_logger(__name__)

# Paths that never require a token
PUBLIC_PATHS: frozenset[str] = frozenset({
    "/health",
    "/healthz",
    "/docs",
    "/redoc",
    "/openapi.json",
})


class JWTMiddleware(BaseHTTPMiddleware):
    """
    Validate the ``Authorization: Bearer <token>`` header on every
    non-public request. On success, stores the decoded payload at
    ``request.state.user``.
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        path = request.url.path

        # Allow public paths and the entire auth namespace through without a token
        if path in PUBLIC_PATHS or path.startswith("/api/v1/auth/"):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing Bearer token"},
            )

        token = auth_header.removeprefix("Bearer ")
        try:
            payload = decode_token(token)
            request.state.user = payload
            log.debug("jwt_authenticated", sub=payload.get("sub"))
        except JWTError as exc:
            log.warning("jwt_invalid", error=str(exc), path=path)
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or expired token"},
            )

        return await call_next(request)
