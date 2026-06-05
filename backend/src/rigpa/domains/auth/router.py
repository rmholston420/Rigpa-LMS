"""
rigpa.domains.auth.router — authentication API endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.auth import schemas, service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=schemas.UserResponse, status_code=201)
async def register(
    payload: schemas.UserCreate,
    session: AsyncSession = Depends(get_session),
) -> schemas.UserResponse:
    return await service.register_user(payload, session)


@router.post("/login", response_model=schemas.TokenResponse)
async def login(
    payload: schemas.LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> schemas.TokenResponse:
    return await service.authenticate_user(payload.email, payload.password, session)


@router.get("/me", response_model=schemas.UserResponse)
async def me(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.UserResponse:
    return await service.get_user_by_id(user_id, session)


@router.post("/refresh", response_model=schemas.TokenResponse)
async def refresh(
    payload: schemas.RefreshRequest,
    session: AsyncSession = Depends(get_session),
) -> schemas.TokenResponse:
    return await service.refresh_token(payload.token, session)
