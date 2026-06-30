"""
rigpa_lms.domains.auth.router — authentication API endpoints.

Endpoints:
  POST /register              — create account
  POST /login                 — JSON login → TokenResponse
  POST /token                 — OAuth2 form login → TokenResponse
  GET  /me                    — current user profile
  PUT  /me/password           — change own password
  POST /password-reset/request  — request a password-reset token (always 202)
  POST /password-reset/confirm  — consume token, set new password
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.auth import schemas, service

router = APIRouter()


# ── Registration ─────────────────────────────────────────────────────────────

@router.post("/register", response_model=schemas.UserResponse, status_code=201)
async def register(
    payload: schemas.UserCreate,
    session: AsyncSession = Depends(get_session),
) -> schemas.UserResponse:
    return await service.register_user(payload, session)


# ── Login ─────────────────────────────────────────────────────────────────────

@router.post("/login", response_model=schemas.TokenResponse)
async def login(
    payload: schemas.LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> schemas.TokenResponse:
    return await service.authenticate_user(payload.email, payload.password, session)


@router.post("/token", response_model=schemas.TokenResponse)
async def token(
    form: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
) -> schemas.TokenResponse:
    """OAuth2 password-flow endpoint — accepts username (or email) + password."""
    return await service.authenticate_user(form.username, form.password, session)


# ── Current user ─────────────────────────────────────────────────────────────

@router.get("/me", response_model=schemas.UserResponse)
async def me(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.UserResponse:
    return await service.get_user_by_id(user_id, session)


@router.put("/me/password", response_model=schemas.TokenResponse)
async def change_password(
    payload: schemas.ChangePasswordRequest,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.TokenResponse:
    return await service.change_user_password(
        user_id, payload.current_password, payload.new_password, session
    )


# ── Password reset ────────────────────────────────────────────────────────────

@router.post("/password-reset/request", status_code=202)
async def password_reset_request(
    payload: schemas.PasswordResetRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """
    Always returns 202 regardless of whether the email exists
    (prevents user-enumeration).
    """
    await service.request_password_reset(payload.email, session)
    return {"detail": "If that email is registered you will receive a reset link."}


@router.post("/password-reset/confirm", status_code=200)
async def password_reset_confirm(
    payload: schemas.PasswordResetConfirm,
    session: AsyncSession = Depends(get_session),
) -> dict:
    await service.confirm_password_reset(payload.token, payload.new_password, session)
    return {"detail": "Password updated successfully."}


# ── Token refresh ─────────────────────────────────────────────────────────────

@router.post("/refresh", response_model=schemas.TokenResponse)
async def refresh(
    payload: schemas.RefreshRequest,
    session: AsyncSession = Depends(get_session),
) -> schemas.TokenResponse:
    return await service.refresh_token(payload.token, session)
