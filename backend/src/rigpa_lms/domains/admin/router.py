"""
rigpa_lms.domains.admin.router — Admin-only system management endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.admin import schemas, service

router = APIRouter()


async def _superuser(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> str:
    svc = service.AdminService(session)
    await svc.assert_superuser(user_id)
    return user_id


@router.get("/users", response_model=list[schemas.AdminUserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 50,
    user_id: str = Depends(_superuser),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.AdminUserResponse]:
    svc = service.AdminService(session)
    return await svc.list_users(skip=skip, limit=limit)


@router.delete("/users/{target_id}", status_code=204)
async def delete_user(
    target_id: UUID,
    user_id: str = Depends(_superuser),
    session: AsyncSession = Depends(get_session),
) -> None:
    svc = service.AdminService(session)
    await svc.delete_user(target_id)


@router.get("/stats", response_model=schemas.SystemStats)
async def system_stats(
    user_id: str = Depends(_superuser),
    session: AsyncSession = Depends(get_session),
) -> schemas.SystemStats:
    svc = service.AdminService(session)
    return await svc.get_stats()


@router.get("/flags", response_model=list[schemas.FeatureFlag])
async def list_flags(
    user_id: str = Depends(_superuser),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.FeatureFlag]:
    return service.AdminService(session).list_feature_flags()


@router.patch("/flags/{name}", response_model=schemas.FeatureFlag)
async def update_flag(
    name: str,
    payload: schemas.FeatureFlagUpdate,
    user_id: str = Depends(_superuser),
    session: AsyncSession = Depends(get_session),
) -> schemas.FeatureFlag:
    result = service.AdminService(session).update_feature_flag(name, payload)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Feature flag {name!r} not found.",
        )
    return result


@router.post("/cache/flush", status_code=204)
async def flush_cache(
    user_id: str = Depends(_superuser),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.AdminService(session).flush_cache()
