"""
rigpa_lms.core.auth.middleware — JWT authentication middleware + dependency.

Extracts the Bearer token from every request (except public paths),
decodes it via rigpa_lms.core.auth.jwt, and stores the subject string in
``request.state.user_id``.

Downstream handlers retrieve the authenticated user via:
  - ``get_current_user`` from rigpa_lms.core.auth.dependencies  (preferred)
  - ``require_auth`` exported from this module               (legacy alias)
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from rigpa_lms.core.auth.jwt import TokenError, TokenExpiredError, extract_subject

# ── Paths that never require authentication ────────────────────────────────────
_PUBLIC_PREFIXES: tuple[str, ...] = (
    "/health",
    "/api/v1/auth/",
    "/api/v1/gutoe/health",          # public domain health check
    "/api/v1/lms/health",            # public domain health check
    "/api/v1/governance/vsm/",       # public system-health endpoint
    "/docs",
    "/redoc",
    "/openapi.json",
)


def _is_public(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in _PUBLIC_PREFIXES)


# ── Starlette middleware ───────────────────────────────────────────────────────


class JWTMiddleware(BaseHTTPMiddleware):
    """Validate Bearer JWT on every non-public request.

    On success sets ``request.state.user_id`` to the token subject string.
    Public paths (see ``_PUBLIC_PREFIXES``) pass through without validation.
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Any) -> Response:  # type: ignore[override]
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

        # Store subject so get_current_user() and any direct state reads work.
        request.state.user_id = subject
        return await call_next(request)


# ── FastAPI dependency (legacy / direct use) ────────────────────────────────

_http_bearer = HTTPBearer(auto_error=True)


async def require_auth(
    credentials: HTTPAuthorizationCredentials = Depends(_http_bearer),
) -> dict[str, str]:
    """FastAPI dependency: validate Bearer token and return ``{"sub": user_id}``.

    Prefer ``get_current_user`` from ``rigpa_lms.core.auth.dependencies`` in
    new code — it returns a namespace object with ``.id`` rather than a dict.
    """
    token = credentials.credentials
    try:
        subject = extract_subject(token)
    except TokenExpiredError as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="Token has expired") from exc
    except TokenError as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"sub": subject}
