"""
Unit tests: AuthService in isolation (no HTTP layer).
Uses the db_session fixture directly.
"""
from __future__ import annotations

import pytest

from rigpa.domains.auth.service import AuthError, AuthService
from rigpa.domains.auth.schemas import UserRegisterRequest


@pytest.mark.asyncio
async def test_register_and_login(db_session):
    svc = AuthService(db_session)

    user = await svc.register(
        UserRegisterRequest(
            email="unit@rigpa.test",
            username="unituser",
            password="Unit1234!",
        )
    )
    assert user.email == "unit@rigpa.test"
    assert user.username == "unituser"

    token_resp = await svc.login("unituser", "Unit1234!")
    assert token_resp.access_token
    assert token_resp.user.id == user.id


@pytest.mark.asyncio
async def test_login_wrong_password_raises(db_session):
    svc = AuthService(db_session)
    await svc.register(
        UserRegisterRequest(
            email="wrong@rigpa.test",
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
        email="dup@rigpa.test", username="dupuser", password="Dup12345!"
    )
    await svc.register(req)
    with pytest.raises(AuthError) as exc_info:
        await svc.register(
            UserRegisterRequest(
                email="dup@rigpa.test", username="otheruser", password="Dup12345!"
            )
        )
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_change_password(db_session):
    svc = AuthService(db_session)
    user = await svc.register(
        UserRegisterRequest(
            email="change@rigpa.test",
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

    # Old password should no longer work
    with pytest.raises(AuthError):
        await svc.login("changepw", "OldPass1!")

    # New password should work
    token_resp = await svc.login("changepw", "NewPass2!")
    assert token_resp.access_token
