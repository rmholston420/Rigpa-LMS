"""
rigpa.domains.auth.service — authentication business logic.

Exposes both the legacy bare-function API (used by the router) and the
class-based ``AuthService`` API (used by domain unit tests).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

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
from rigpa.domains.auth.schemas import (
    TokenResponse,
    UserCreate,
    UserResponse,
    UserUpdate,
)

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Domain exception
# ---------------------------------------------------------------------------

class AuthError(Exception):
    """Raised by AuthService for authentication/authorisation failures."""

    def __init__(self, detail: str, status_code: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Token response with embedded user (used by AuthService.login)
# ---------------------------------------------------------------------------

@dataclass
class TokenWithUser:
    access_token: str
    token_type: str
    user: UserResponse


@dataclass
class MessageResult:
    message: str


# ---------------------------------------------------------------------------
# Class-based service (consumed by domain tests)
# ---------------------------------------------------------------------------

class AuthService:
    """Stateless service object — wraps an AsyncSession."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def register(self, payload: UserCreate) -> UserResponse:
        existing = await self._session.execute(
            select(User).where(
                (User.email == payload.email)
                | (User.username == payload.username)
            )
        )
        if existing.scalars().first():
            raise AuthError("Email or username already registered.", status_code=409)

        user = User(
            email=payload.email,
            username=payload.username or "",
            display_name=getattr(payload, "display_name", "") or "",
            hashed_password=hash_password(payload.password),
        )
        self._session.add(user)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(user)
        log.info("user_registered", user_id=user.id)
        return UserResponse.model_validate(user)

    async def login(self, username_or_email: str, password: str) -> TokenWithUser:
        """Authenticate by username OR email, return token + user."""
        result = await self._session.execute(
            select(User).where(
                (User.username == username_or_email)
                | (User.email == username_or_email)
            )
        )
        user = result.scalars().first()
        if not user or not verify_password(password, user.hashed_password):
            raise AuthError("Invalid credentials.", status_code=401)
        if not user.is_active:
            raise AuthError("User account is inactive.", status_code=403)
        token = create_access_token(subject=user.id)
        return TokenWithUser(
            access_token=token,
            token_type="bearer",
            user=UserResponse.model_validate(user),
        )

    async def authenticate(self, email: str, password: str) -> TokenResponse:
        """Authenticate by email only, return plain TokenResponse."""
        result = await self._session.execute(
            select(User).where(User.email == email)
        )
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

    async def get_by_email(self, email: str) -> Optional[User]:
        result = await self._session.execute(
            select(User).where(User.email == email)
        )
        return result.scalars().first()

    async def get_by_id(self, user_id: str) -> UserResponse:
        result = await self._session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalars().first()
        if not user:
            raise AuthError("User not found.", status_code=404)
        return UserResponse.model_validate(user)

    async def update(self, user_id: str, payload: UserUpdate) -> UserResponse:
        result = await self._session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalars().first()
        if not user:
            raise AuthError("User not found.", status_code=404)
        for field, value in payload.model_dump(exclude_none=True).items():
            setattr(user, field, value)
        await self._session.commit()
        await self._session.refresh(user)
        return UserResponse.model_validate(user)

    async def deactivate(self, user_id: str) -> MessageResult:
        result = await self._session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalars().first()
        if not user:
            raise AuthError("User not found.", status_code=404)
        user.is_active = False
        await self._session.commit()
        return MessageResult(message="User deactivated.")

    async def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
    ) -> MessageResult:
        result = await self._session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalars().first()
        if not user:
            raise AuthError("User not found.", status_code=404)
        if not verify_password(current_password, user.hashed_password):
            raise AuthError("Current password is incorrect.", status_code=401)
        user.hashed_password = hash_password(new_password)
        await self._session.commit()
        return MessageResult(message="Password updated successfully.")


# ---------------------------------------------------------------------------
# Legacy bare-function API (used by the router)
# ---------------------------------------------------------------------------

async def register_user(
    payload: UserCreate,
    session: AsyncSession,
) -> UserResponse:
    svc = AuthService(session)
    try:
        return await svc.register(payload)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


async def authenticate_user(
    email: str,
    password: str,
    session: AsyncSession,
) -> TokenResponse:
    return await AuthService(session).authenticate(email, password)


async def get_user_by_id(
    user_id: str,
    session: AsyncSession,
) -> UserResponse:
    try:
        return await AuthService(session).get_by_id(user_id)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User inactive or deleted.",
        )
    new_token = create_access_token(subject=user.id)
    return TokenResponse(access_token=new_token)
