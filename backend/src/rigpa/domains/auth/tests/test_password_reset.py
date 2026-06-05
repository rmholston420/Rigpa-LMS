"""
Tests: POST /api/v1/auth/password-reset/request
       POST /api/v1/auth/password-reset/confirm
"""
from __future__ import annotations

import pytest
from sqlalchemy import select
from rigpa.domains.auth.models import User


@pytest.mark.asyncio
async def test_reset_request_known_email(http_client, existing_user):
    """Always returns 200 to prevent email enumeration."""
    resp = await http_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "lama@rigpa.test"},
    )
    assert resp.status_code == 200
    assert "reset link" in resp.json()["message"]


@pytest.mark.asyncio
async def test_reset_request_unknown_email(http_client):
    """Unknown email still returns 200 (no enumeration)."""
    resp = await http_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "ghost@rigpa.test"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_reset_confirm_valid_token(http_client, existing_user, db_session):
    """Manually set a reset token, then confirm it."""
    import secrets
    from datetime import datetime, timedelta, timezone

    token = secrets.token_urlsafe(32)
    existing_user.password_reset_token = token
    existing_user.password_reset_expires = datetime.now(tz=timezone.utc) + timedelta(hours=1)
    db_session.add(existing_user)
    await db_session.commit()

    resp = await http_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "Reset999Pass!"},
    )
    assert resp.status_code == 200
    assert "reset" in resp.json()["message"].lower()


@pytest.mark.asyncio
async def test_reset_confirm_invalid_token(http_client):
    resp = await http_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "bogustoken", "new_password": "Reset999Pass!"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_reset_confirm_expired_token(http_client, existing_user, db_session):
    import secrets
    from datetime import datetime, timedelta, timezone

    token = secrets.token_urlsafe(32)
    existing_user.password_reset_token = token
    existing_user.password_reset_expires = datetime.now(tz=timezone.utc) - timedelta(hours=1)
    db_session.add(existing_user)
    await db_session.commit()

    resp = await http_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "Reset999Pass!"},
    )
    assert resp.status_code == 400
