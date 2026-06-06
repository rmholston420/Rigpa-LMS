"""domains/admin/router.py — Admin FastAPI router (superuser-only)."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session
from rigpa.domains.admin.schemas import (
    CacheFlushResponse,
    FeatureFlag,
    FeatureFlagUpdate,
    SystemStats,
    UserAdminResponse,
)
from rigpa.domains.admin.service import AdminService
from rigpa.domains.auth.schemas import UserResponse

router = APIRouter()


def _superuser(current_user: Annotated[UserResponse, Depends(get_current_user)]) -> UserResponse:
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Superuser required")
    return current_user


def _svc(session: Annotated[AsyncSession, Depends(get_session)]) -> AdminService:
    return AdminService(session)


# ── Users ─────────────────────────────────────────────────────────────────────

@router.get("/users", response_model=list[UserAdminResponse])
async def list_users(
    _: Annotated[UserResponse, Depends(_superuser)],
    svc: Annotated[AdminService, Depends(_svc)],
    skip: int = 0,
    limit: int = 50,
) -> list[UserAdminResponse]:
    return await svc.list_users(skip=skip, limit=limit)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    _: Annotated[UserResponse, Depends(_superuser)],
    svc: Annotated[AdminService, Depends(_svc)],
) -> None:
    deleted = await svc.delete_user(user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")


# ── Stats ─────────────────────────────────────────────────────────────────────

@router.get("/stats", response_model=SystemStats)
async def get_stats(
    _: Annotated[UserResponse, Depends(_superuser)],
    svc: Annotated[AdminService, Depends(_svc)],
) -> SystemStats:
    return await svc.get_stats()


# ── Feature Flags ─────────────────────────────────────────────────────────────

@router.get("/flags", response_model=list[FeatureFlag])
async def list_flags(
    _: Annotated[UserResponse, Depends(_superuser)],
    svc: Annotated[AdminService, Depends(_svc)],
) -> list[FeatureFlag]:
    return svc.list_feature_flags()


@router.patch("/flags/{name}", response_model=FeatureFlag)
async def update_flag(
    name: str,
    payload: FeatureFlagUpdate,
    _: Annotated[UserResponse, Depends(_superuser)],
    svc: Annotated[AdminService, Depends(_svc)],
) -> FeatureFlag:
    flag = svc.update_feature_flag(name, payload)
    if flag is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flag not found")
    return flag


# ── Cache ─────────────────────────────────────────────────────────────────────

@router.post("/cache/flush", response_model=CacheFlushResponse)
async def flush_cache(
    _: Annotated[UserResponse, Depends(_superuser)],
    svc: Annotated[AdminService, Depends(_svc)],
) -> CacheFlushResponse:
    return await svc.flush_cache()
