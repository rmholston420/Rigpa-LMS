"""
rigpa.domains.auth.router
──────────────────────────
FastAPI router for auth endpoints (mounted at /api/v1/auth).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_db
from rigpa.core.security import get_current_user_id
from rigpa.domains.auth.schemas import (
    MessageResponse,
    PasswordChangeRequest,
    PasswordResetConfirmSchema,
    PasswordResetRequestSchema,
    TokenResponse,
    UserRegisterRequest,
    UserResponse,
)
from rigpa.domains.auth.service import AuthError, AuthService

router = APIRouter(tags=["auth"])


def _raise(exc: AuthError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    body: UserRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Create a new user account."""
    try:
        return await AuthService(db).register(body)
    except AuthError as exc:
        _raise(exc)


@router.post("/token", response_model=TokenResponse)
async def login_form(
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """OAuth2 password flow — used by the OpenAPI docs 'Authorize' button."""
    try:
        return await AuthService(db).login(
            username_or_email=form.username, password=form.password
        )
    except AuthError as exc:
        _raise(exc)


@router.post("/login", response_model=TokenResponse)
async def login_json(
    body: dict,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """JSON login endpoint for frontend clients."""
    try:
        from rigpa.domains.auth.schemas import UserLoginRequest  # noqa: PLC0415

        req = UserLoginRequest(**body)
        return await AuthService(db).login(
            username_or_email=req.username_or_email, password=req.password
        )
    except AuthError as exc:
        _raise(exc)


@router.get("/me", response_model=UserResponse)
async def me(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Return the current authenticated user."""
    try:
        return await AuthService(db).get_me(user_id)
    except AuthError as exc:
        _raise(exc)


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: PasswordChangeRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Change password for the authenticated user."""
    try:
        return await AuthService(db).change_password(
            user_id=user_id,
            current_password=body.current_password,
            new_password=body.new_password,
        )
    except AuthError as exc:
        _raise(exc)


@router.post("/password-reset/request", response_model=MessageResponse)
async def password_reset_request(
    body: PasswordResetRequestSchema,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Request a password reset token (always returns 200)."""
    return await AuthService(db).request_password_reset(body.email)


@router.post("/password-reset/confirm", response_model=MessageResponse)
async def password_reset_confirm(
    body: PasswordResetConfirmSchema,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Confirm a password reset using the emailed token."""
    try:
        return await AuthService(db).confirm_password_reset(
            token=body.token, new_password=body.new_password
        )
    except AuthError as exc:
        _raise(exc)
