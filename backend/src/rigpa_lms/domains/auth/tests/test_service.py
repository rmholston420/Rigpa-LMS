"""
Unit tests for AuthService — called directly, no HTTP layer.
All emails use @example.com (pydantic rejects .test/.local TLDs).
Passwords meet the 8-char / uppercase / digit policy enforced by UserCreate.
"""
from __future__ import annotations

import pytest

from rigpa_lms.domains.auth.service import AuthError, AuthService
from rigpa_lms.domains.auth.schemas import UserCreate, UserUpdate


@pytest.mark.asyncio
async def test_register_and_get_by_email(db_session):
    svc = AuthService(db_session)
    user_read = await svc.register(
        UserCreate(
            email="direct@example.com",
            username="directuser",
            display_name="Direct",
            password="CorrectHorse1!",
        )
    )
    assert user_read.email == "direct@example.com"
    fetched = await svc.get_by_email("direct@example.com")
    assert fetched is not None
    assert str(fetched.id) == str(user_read.id)


@pytest.mark.asyncio
async def test_duplicate_registration_raises_409(db_session):
    svc = AuthService(db_session)
    payload = UserCreate(
        email="dupe@example.com",
        username="dupeuser",
        display_name="D",
        password="CorrectHorse1!",
    )
    await svc.register(payload)
    with pytest.raises(AuthError) as exc_info:
        await svc.register(payload)
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_authenticate_success(db_session):
    svc = AuthService(db_session)
    await svc.register(
        UserCreate(
            email="auth@example.com",
            username="authuser",
            display_name="Auth",
            password="CorrectHorse1!",
        )
    )
    token_resp = await svc.authenticate("auth@example.com", "CorrectHorse1!")
    assert token_resp.token_type == "bearer"
    assert len(token_resp.access_token) > 10


@pytest.mark.asyncio
async def test_authenticate_wrong_password_raises_401(db_session):
    svc = AuthService(db_session)
    await svc.register(
        UserCreate(
            email="wrongpw@example.com",
            username="wrongpwuser",
            display_name="W",
            password="CorrectHorse1!",
        )
    )
    with pytest.raises(Exception) as exc_info:
        await svc.authenticate("wrongpw@example.com", "NotTheRightOne1!")
    assert getattr(exc_info.value, "status_code", None) == 401


@pytest.mark.asyncio
async def test_update_display_name(db_session):
    svc = AuthService(db_session)
    user_read = await svc.register(
        UserCreate(
            email="update@example.com",
            username="updateuser",
            display_name="Old Name",
            password="CorrectHorse1!",
        )
    )
    updated = await svc.update(user_read.id, UserUpdate(display_name="New Name"))
    assert updated.display_name == "New Name"


@pytest.mark.asyncio
async def test_deactivate_blocks_login(db_session):
    svc = AuthService(db_session)
    user_read = await svc.register(
        UserCreate(
            email="deact@example.com",
            username="deactuser",
            display_name="Deact",
            password="CorrectHorse1!",
        )
    )
    await svc.deactivate(user_read.id)
    with pytest.raises(Exception) as exc_info:
        await svc.authenticate("deact@example.com", "CorrectHorse1!")
    assert getattr(exc_info.value, "status_code", None) == 403
