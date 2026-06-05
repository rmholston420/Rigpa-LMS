"""
Tests for GET/PATCH/DELETE /api/v1/auth/me
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_get_me(client, registered_user, auth_headers):
    resp = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "lama@rigpa.test"
    assert data["display_name"] == "Test Lama"


@pytest.mark.asyncio
async def test_get_me_unauthenticated(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_get_me_invalid_token(client):
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer totally.invalid.token"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_update_me_display_name(client, registered_user, auth_headers):
    resp = await client.patch(
        "/api/v1/auth/me",
        headers=auth_headers,
        json={"display_name": "Enlightened Lama"},
    )
    assert resp.status_code == 200
    assert resp.json()["display_name"] == "Enlightened Lama"


@pytest.mark.asyncio
async def test_update_me_password(client, registered_user, auth_headers):
    """After a password change the old token still works (JWT is stateless)."""
    resp = await client.patch(
        "/api/v1/auth/me",
        headers=auth_headers,
        json={"password": "new-secure-passphrase"},
    )
    assert resp.status_code == 200

    # New password works for login
    login_resp = await client.post(
        "/api/v1/auth/token",
        json={"email": "lama@rigpa.test", "password": "new-secure-passphrase"},
    )
    assert login_resp.status_code == 200


@pytest.mark.asyncio
async def test_deactivate_me(client, registered_user, auth_headers):
    resp = await client.delete("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["message"] == "Account deactivated"

    # Deactivated user cannot obtain a new token
    login_resp = await client.post(
        "/api/v1/auth/token",
        json={"email": "lama@rigpa.test", "password": "correct-horse-battery"},
    )
    assert login_resp.status_code == 403
