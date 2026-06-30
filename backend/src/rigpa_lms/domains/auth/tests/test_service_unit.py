"""
Unit tests: AuthService in isolation (no HTTP layer).
All emails use @example.com (pydantic rejects .test/.local TLDs).
"""
from __future__ import annotations

import pytest

from rigpa_lms.domains.auth.service import AuthError, AuthService
from rigpa_lms.domains.auth.schemas import UserRegisterRequest


@pytest.mark.asyncio
async def test_register_and_login(db_session):
    svc = AuthService(db_session)
    user = await svc.register(
        UserRegisterRequest(
            email="unit@example.com",
            username="unituser",
            password="Unit1234!",
        )
    )
    assert user.email == "unit@example.com"
    assert user.username == "unituser"

    token_resp = await svc.login("unituser", "Unit1234!")
    assert token_resp.access_token
    assert token_resp.user.id == user.id


@pytest.mark.asyncio
async def test_login_wrong_password_raises(db_session):
    svc = AuthService(db_session)
    await svc.register(
        UserRegisterRequest(
            email="wrong@example.com",
            username="wrongpw",
            password="Correct1!",
        )
    )
    with pytest.raises(AuthError) as exc_info:
        await svc.login("wrongpw", "BadPass1!")
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_duplicate_email_raises(db_session):
    svc = AuthService(db_session)
    req = UserRegisterRequest(
        email="dup@example.com", username="dupuser", password="Dup12345!"
    )
    await svc.register(req)
    with pytest.raises(AuthError) as exc_info:
        await svc.register(
            UserRegisterRequest(
                email="dup@example.com", username="otheruser", password="Dup12345!"
            )
        )
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_change_password(db_session):
    svc = AuthService(db_session)
    user = await svc.register(
        UserRegisterRequest(
            email="change@example.com",
            username="changepw",
            password="OldPass1!",
        )
    )
    result = await svc.change_password(
        user_id=user.id,
        current_password="OldPass1!",
        new_password="NewPass2!",
    )
    assert "updated" in result.message.lower()
    with pytest.raises(AuthError):
        await svc.login("changepw", "OldPass1!")
    token_resp = await svc.login("changepw", "NewPass2!")
    assert token_resp.access_token
