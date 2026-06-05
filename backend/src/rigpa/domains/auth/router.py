"""
rigpa.domains.auth.router
──────────────────────────
HTTP endpoints for the auth domain.

Mounted at /api/v1/auth by the root v1 router.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_db
from rigpa.core.security import get_current_user_id
from rigpa.domains.auth.schemas import (
    MessageResponse,
    TokenRequest,
    TokenResponse,
    UserCreate,
    UserRead,
    UserUpdate,
)
from rigpa.domains.auth.service import AuthService

router = APIRouter(tags=["auth"])


def _svc(db: AsyncSession = Depends(get_db)) -> AuthService:
    return AuthService(db)


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
async def register(
    payload: UserCreate,
    svc: AuthService = Depends(_svc),
) -> UserRead:
    return await svc.register(payload)


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Obtain a JWT access token",
)
async def login(
    payload: TokenRequest,
    svc: AuthService = Depends(_svc),
) -> TokenResponse:
    return await svc.authenticate(payload.email, payload.password)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get the authenticated user's profile",
)
async def get_me(
    user_id: str = Depends(get_current_user_id),
    svc: AuthService = Depends(_svc),
) -> UserRead:
    user = await svc.require_by_id(uuid.UUID(user_id))
    from rigpa.domains.auth.schemas import UserRead as UR  # noqa: PLC0415
    return UR.model_validate(user)


@router.patch(
    "/me",
    response_model=UserRead,
    summary="Update the authenticated user's profile",
)
async def update_me(
    payload: UserUpdate,
    user_id: str = Depends(get_current_user_id),
    svc: AuthService = Depends(_svc),
) -> UserRead:
    return await svc.update(uuid.UUID(user_id), payload)


@router.delete(
    "/me",
    response_model=MessageResponse,
    summary="Deactivate the authenticated user's account",
)
async def deactivate_me(
    user_id: str = Depends(get_current_user_id),
    svc: AuthService = Depends(_svc),
) -> MessageResponse:
    await svc.deactivate(uuid.UUID(user_id))
    return MessageResponse(message="Account deactivated")
