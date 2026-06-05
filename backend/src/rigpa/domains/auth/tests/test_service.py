"""
Unit tests for AuthService — called directly, no HTTP.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from rigpa.domains.auth.schemas import UserCreate, UserUpdate
from rigpa.domains.auth.service import AuthService


@pytest.mark.asyncio
async def test_register_and_get_by_email(db_session):
    svc = AuthService(db_session)
    user_read = await svc.register(
        UserCreate(
            email="direct@rigpa.test",
            display_name="Direct",
            password="correct-horse-battery",
        )
    )
    assert user_read.email == "direct@rigpa.test"

    fetched = await svc.get_by_email("direct@rigpa.test")
    assert fetched is not None
    assert str(fetched.id) == str(user_read.id)


@pytest.mark.asyncio
async def test_duplicate_registration_raises_409(db_session):
    svc = AuthService(db_session)
    payload = UserCreate(
        email="dupe@rigpa.test", display_name="D", password="correct-horse-battery"
    )
    await svc.register(payload)
    with pytest.raises(HTTPException) as exc_info:
        await svc.register(payload)
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_authenticate_success(db_session):
    svc = AuthService(db_session)
    await svc.register(
        UserCreate(
            email="auth@rigpa.test",
            display_name="Auth",
            password="correct-horse-battery",
        )
    )
    token_resp = await svc.authenticate("auth@rigpa.test", "correct-horse-battery")
    assert token_resp.token_type == "bearer"
    assert len(token_resp.access_token) > 10


@pytest.mark.asyncio
async def test_authenticate_wrong_password_raises_401(db_session):
    svc = AuthService(db_session)
    await svc.register(
        UserCreate(
            email="wrongpw@rigpa.test",
            display_name="W",
            password="correct-horse-battery",
        )
    )
    with pytest.raises(HTTPException) as exc_info:
        await svc.authenticate("wrongpw@rigpa.test", "not-the-right-one")
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_update_display_name(db_session):
    svc = AuthService(db_session)
    user_read = await svc.register(
        UserCreate(
            email="update@rigpa.test",
            display_name="Old Name",
            password="correct-horse-battery",
        )
    )
    updated = await svc.update(user_read.id, UserUpdate(display_name="New Name"))
    assert updated.display_name == "New Name"


@pytest.mark.asyncio
async def test_deactivate_blocks_login(db_session):
    svc = AuthService(db_session)
    user_read = await svc.register(
        UserCreate(
            email="deact@rigpa.test",
            display_name="Deact",
            password="correct-horse-battery",
        )
    )
    await svc.deactivate(user_read.id)
    with pytest.raises(HTTPException) as exc_info:
        await svc.authenticate("deact@rigpa.test", "correct-horse-battery")
    assert exc_info.value.status_code == 403
