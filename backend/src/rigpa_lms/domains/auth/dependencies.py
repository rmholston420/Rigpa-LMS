"""
rigpa_lms.domains.auth.dependencies
────────────────────────────────
Reusable FastAPI dependencies for auth checks.
Import these into any domain router that needs authentication.
"""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.auth.models import User


async def get_current_user(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> User:
    """Resolve the JWT subject to a live User ORM object."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or deactivated",
        )
    return user


async def require_superuser(current_user: User = Depends(get_current_user)) -> User:
    """Raise 403 if the current user is not a superuser."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superuser access required",
        )
    return current_user
