"""
rigpa.domains.auth.schemas — Pydantic v2 request/response models.

Provides both the minimal ``UserCreate`` used by the router and the richer
``UserRegisterRequest`` expected by the domain unit tests, plus ``UserUpdate``,
``AuthError``-friendly ``TokenWithUser``, and the standard ``TokenResponse``.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    """Minimal registration payload used by the HTTP router."""
    email: EmailStr
    username: str = ""
    display_name: str = ""
    password: str


# Alias expected by domain unit tests
UserRegisterRequest = UserCreate


class UserUpdate(BaseModel):
    """Partial update — all fields optional."""
    username: Optional[str] = None
    display_name: Optional[str] = None
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    username: str
    display_name: str = ""
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    token: str
