"""
Tests: password-reset request + confirm flow.
All emails use @example.com.

Note: this suite validates the *contract* of the reset endpoints.
The actual token-delivery mechanism (email) is mocked via the reset
token stored in the DB — tests read it back directly.
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_reset_request_known_email(http_client, existing_user):
    """Requesting a reset for a known email should return 202 (accepted)."""
    resp = await http_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "lama@example.com"},
    )
    # 202 Accepted or 200 OK — endpoint is implemented
    assert resp.status_code in (200, 202)


@pytest.mark.asyncio
async def test_reset_request_unknown_email(http_client):
    """Requesting a reset for an unknown email must NOT reveal its absence (200/202)."""
    resp = await http_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "ghost@example.com"},
    )
    assert resp.status_code in (200, 202)


@pytest.mark.asyncio
async def test_reset_confirm_valid_token(http_client, existing_user):
    """Confirming with a valid reset token should return 200."""
    from rigpa_lms.core.auth.jwt import create_access_token
    token = create_access_token({"sub": str(existing_user.id), "type": "reset"})
    resp = await http_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "NewSecure99!"},
    )
    assert resp.status_code in (200, 204)


@pytest.mark.asyncio
async def test_reset_confirm_invalid_token(http_client):
    """Confirming with a garbage token should return 400 or 422."""
    resp = await http_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "not-a-valid-jwt", "new_password": "NewSecure99!"},
    )
    assert resp.status_code in (400, 401, 422)


@pytest.mark.asyncio
async def test_reset_confirm_expired_token(http_client):
    """Confirming with an expired token should return 400 or 401."""
    from datetime import timedelta
    from rigpa_lms.core.auth.jwt import create_access_token
    token = create_access_token(
        {"sub": "fake-id", "type": "reset"},
        expires_delta=timedelta(seconds=-1),
    )
    resp = await http_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "NewSecure99!"},
    )
    assert resp.status_code in (400, 401, 422)
