"""
rigpa_lms.core.auth.dependencies — FastAPI dependency for the current user.

The JWT middleware (middleware.py) validates the Bearer token and stores
the subject string in ``request.state.user_id``.  This dependency reads
that value and exposes it as a simple object with an ``.id`` attribute
so that service calls like ``str(current_user.id)`` work without change.

Usage::

    from fastapi import Depends
    from rigpa_lms.core.auth.dependencies import get_current_user

    @router.get("/me")
    async def me(user = Depends(get_current_user)):
        return {"id": user.id}
"""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import HTTPException, Request


def get_current_user(request: Request) -> SimpleNamespace:
    """
    FastAPI dependency that reads the ``user_id`` stored by ``JWTMiddleware``.

    Returns a ``SimpleNamespace`` with a single attribute::

        .id   – the JWT ``sub`` claim (str)

    Raises ``HTTP 401`` if the middleware did not populate
    ``request.state.user_id`` (i.e. the request reached the router
    without passing through auth, which should never happen in prod).
    """
    user_id: str | None = getattr(request.state, "user_id", None)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return SimpleNamespace(id=user_id)
