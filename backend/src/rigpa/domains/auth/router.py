"""auth/router.py — FastAPI router for authentication endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session
from rigpa.domains.auth import service
from rigpa.domains.auth.schemas import (
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
)

router = APIRouter()


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    data: UserCreate,
    db: AsyncSession = Depends(get_session),
) -> UserResponse:
    return await service.register_user(db, data)


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    db: AsyncSession = Depends(get_session),
) -> TokenResponse:
    user = await service.authenticate_user(db, data.email, data.password)
    return service.create_token(user)


@router.get("/me", response_model=UserResponse)
async def me(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> UserResponse:
    import uuid
    return await service.get_user_by_id(db, uuid.UUID(current_user["sub"]))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_session),
) -> TokenResponse:
    return await service.refresh_token(db, data.token)
