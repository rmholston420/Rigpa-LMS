"""
rigpa.core.auth.middleware — JWT authentication middleware.

Extracts the Bearer token from every request (except public paths),
decodes it via rigpa.core.auth.jwt, and stores the subject in
``request.state.user_id``.

Downstream handlers use ``get_current_user_id`` from
rigpa.core.security to retrieve the value.

All JWT operations delegate to rigpa.core.auth.jwt — no hand-rolled
Base64 parsing or signature verification anywhere in this file.
"""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from rigpa.core.auth.jwt import TokenError, TokenExpiredError, extract_subject

# ── Paths that never require authentication ───────────────────────────────────
_PUBLIC_PREFIXES: tuple[str, ...] = (
    "/health",
    "/api/v1/auth/",
    "/docs",
    "/redoc",
    "/openapi.json",
)


def _is_public(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in _PUBLIC_PREFIXES)


class JWTMiddleware(BaseHTTPMiddleware):
    """Validate Bearer JWT on every non-public request."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: any) -> Response:  # type: ignore[override]
        if _is_public(request.url.path):
            return await call_next(request)

        auth_header: str | None = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing or malformed Authorization header"},
            )

        token = auth_header.removeprefix("Bearer ").strip()

        try:
            subject = extract_subject(token)
        except TokenExpiredError:
            return JSONResponse(
                status_code=401,
                content={"detail": "Token has expired"},
            )
        except TokenError as exc:
            return JSONResponse(
                status_code=401,
                content={"detail": str(exc)},
            )

        request.state.user_id = subject
        return await call_next(request)
