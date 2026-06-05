"""
rigpa.core.auth.dependencies — FastAPI dependency for the current user.

Usage::

    from fastapi import Depends
    from rigpa.core.auth.dependencies import get_current_user

    @router.get("/me")
    async def me(user: dict = Depends(get_current_user)):
        return user
"""

from __future__ import annotations

from fastapi import HTTPException, Request


def get_current_user(request: Request) -> dict:
    """
    FastAPI dependency that extracts the decoded JWT payload set
    by ``JWTMiddleware``.

    Raises ``HTTP 401`` if the middleware has not populated
    ``request.state.user`` (e.g. a misconfigured public route).
    """
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
