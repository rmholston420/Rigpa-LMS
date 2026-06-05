"""
rigpa.domains.auth.service
───────────────────────────
Business logic for auth: register, login, password change, password reset.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.config import settings
from rigpa.core.events.bus import get_event_bus
from rigpa.core.events import types as EventTypes
from rigpa.core.logging import get_logger
from rigpa.core.security import create_access_token, hash_password, verify_password
from rigpa.domains.auth.models import User
from rigpa.domains.auth.repository import UserRepository
from rigpa.domains.auth.schemas import (
    MessageResponse,
    TokenResponse,
    UserRegisterRequest,
    UserResponse,
)

log = get_logger(__name__)

_TOKEN_EXPIRY_HOURS = 2


class AuthError(Exception):
    """Domain-level auth error with a human-readable message."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = UserRepository(session)
        self._bus = get_event_bus()

    # ── Registration ───────────────────────────────────────────────────────────

    async def register(self, req: UserRegisterRequest) -> UserResponse:
        if await self._repo.email_exists(req.email):
            raise AuthError("Email already registered.", status_code=409)
        if await self._repo.username_exists(req.username):
            raise AuthError("Username already taken.", status_code=409)

        user = User(
            email=req.email.lower(),
            username=req.username,
            hashed_password=hash_password(req.password),
            display_name=req.display_name,
        )
        user = await self._repo.create(user)
        log.info("user_registered", user_id=user.id, email=user.email)
        await self._bus.publish_background(
            EventTypes.USER_REGISTERED, {"user_id": user.id, "email": user.email}
        )
        return UserResponse.model_validate(user)

    # ── Login ─────────────────────────────────────────────────────────────────

    async def login(self, username_or_email: str, password: str) -> TokenResponse:
        user = await self._repo.get_by_username_or_email(username_or_email)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthError("Invalid credentials.", status_code=401)
        if not user.is_active:
            raise AuthError("Account is disabled.", status_code=403)

        user.last_login_at = datetime.now(tz=timezone.utc)
        await self._repo.save(user)

        token = create_access_token(subject=user.id)
        log.info("user_login", user_id=user.id)
        await self._bus.publish_background(EventTypes.USER_LOGIN, {"user_id": user.id})

        return TokenResponse(
            access_token=token,
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        )

    # ── Me ────────────────────────────────────────────────────────────────────

    async def get_me(self, user_id: str) -> UserResponse:
        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise AuthError("User not found.", status_code=404)
        return UserResponse.model_validate(user)

    # ── Password change ───────────────────────────────────────────────────────

    async def change_password(
        self, user_id: str, current_password: str, new_password: str
    ) -> MessageResponse:
        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise AuthError("User not found.", status_code=404)
        if not verify_password(current_password, user.hashed_password):
            raise AuthError("Current password is incorrect.", status_code=400)

        user.hashed_password = hash_password(new_password)
        await self._repo.save(user)
        log.info("password_changed", user_id=user.id)
        await self._bus.publish_background(
            EventTypes.USER_PASSWORD_CHANGED, {"user_id": user.id}
        )
        return MessageResponse(message="Password updated successfully.")

    # ── Password reset ────────────────────────────────────────────────────────

    async def request_password_reset(self, email: str) -> MessageResponse:
        """Always returns success to prevent email enumeration."""
        user = await self._repo.get_by_email(email)
        if user is not None and user.is_active:
            token = secrets.token_urlsafe(32)
            user.password_reset_token = token
            user.password_reset_expires = datetime.now(tz=timezone.utc) + timedelta(
                hours=_TOKEN_EXPIRY_HOURS
            )
            await self._repo.save(user)
            log.info("password_reset_requested", user_id=user.id)
            # In production, send email here via a background task.
            # For now, log the token (development only).
            log.debug("password_reset_token", token=token)
        return MessageResponse(
            message="If that email exists, a reset link has been sent."
        )

    async def confirm_password_reset(
        self, token: str, new_password: str
    ) -> MessageResponse:
        user = await self._repo.get_by_reset_token(token)
        if user is None:
            raise AuthError("Invalid or expired reset token.", status_code=400)
        if user.password_reset_expires is None or datetime.now(
            tz=timezone.utc
        ) > user.password_reset_expires:
            raise AuthError("Reset token has expired.", status_code=400)

        user.hashed_password = hash_password(new_password)
        user.password_reset_token = None
        user.password_reset_expires = None
        await self._repo.save(user)
        log.info("password_reset_confirmed", user_id=user.id)
        return MessageResponse(message="Password has been reset.")
