"""
rigpa.domains.auth.service — authentication business logic.

All write paths call ``session.commit()`` so that subsequent requests on a
different session (including the in-memory SQLite test DB) see the committed
row immediately.
"""
from __future__ import annotations

import structlog
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from rigpa.domains.auth.models import User
from rigpa.domains.auth.schemas import TokenResponse, UserCreate, UserResponse

log = structlog.get_logger(__name__)


async def register_user(
    payload: UserCreate,
    session: AsyncSession,
) -> UserResponse:
    # Check uniqueness
    existing = await session.execute(
        select(User).where(
            (User.email == payload.email) | (User.username == payload.username)
        )
    )
    if existing.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already registered.",
        )

    user = User(
        email=payload.email,
        username=payload.username,
        hashed_password=hash_password(payload.password),
    )
    session.add(user)
    await session.flush()      # populate id before returning
    await session.commit()     # make visible to subsequent requests
    await session.refresh(user)
    log.info("user_registered", user_id=user.id)
    return UserResponse.model_validate(user)


async def authenticate_user(
    email: str,
    password: str,
    session: AsyncSession,
) -> TokenResponse:
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalars().first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    token = create_access_token(subject=user.id)
    return TokenResponse(access_token=token)


async def get_user_by_id(
    user_id: str,
    session: AsyncSession,
) -> UserResponse:
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return UserResponse.model_validate(user)


async def refresh_token(
    token: str,
    session: AsyncSession,
) -> TokenResponse:
    payload = decode_access_token(token)
    user_id: str | None = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or deleted.")
    new_token = create_access_token(subject=user.id)
    return TokenResponse(access_token=new_token)
