"""
rigpa.domains.auth.service
───────────────────────────
AuthService — all business logic for the auth domain.
The router calls this; tests call this directly with a real DB session.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.config import settings
from rigpa.core.logging import get_logger
from rigpa.core.security import create_access_token, hash_password, verify_password
from rigpa.domains.auth.models import User
from rigpa.domains.auth.schemas import TokenResponse, UserCreate, UserRead, UserUpdate

log = get_logger(__name__)


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Queries ───────────────────────────────────────────────────────────────

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self._db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        result = await self._db.execute(
            select(User).where(User.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def require_by_id(self, user_id: uuid.UUID) -> User:
        user = await self.get_by_id(user_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user

    # ── Mutations ─────────────────────────────────────────────────────────────

    async def register(self, payload: UserCreate) -> UserRead:
        existing = await self.get_by_email(payload.email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )
        user = User(
            email=payload.email.lower(),
            display_name=payload.display_name,
            hashed_password=hash_password(payload.password),
        )
        self._db.add(user)
        await self._db.flush()  # assign PK before returning
        log.info("user_registered", user_id=str(user.id), email=user.email)
        return UserRead.model_validate(user)

    async def update(self, user_id: uuid.UUID, payload: UserUpdate) -> UserRead:
        user = await self.require_by_id(user_id)
        if payload.display_name is not None:
            user.display_name = payload.display_name
        if payload.password is not None:
            user.hashed_password = hash_password(payload.password)
        await self._db.flush()
        return UserRead.model_validate(user)

    async def deactivate(self, user_id: uuid.UUID) -> None:
        user = await self.require_by_id(user_id)
        user.is_active = False
        await self._db.flush()
        log.info("user_deactivated", user_id=str(user_id))

    # ── Auth ──────────────────────────────────────────────────────────────────

    async def authenticate(self, email: str, password: str) -> TokenResponse:
        user = await self.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated",
            )
        expire_minutes = settings.access_token_expire_minutes
        token = create_access_token(
            subject=str(user.id),
            expires_delta=timedelta(minutes=expire_minutes),
        )
        log.info("user_login", user_id=str(user.id))
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expire_minutes * 60,
        )
