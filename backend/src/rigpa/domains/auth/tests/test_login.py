"""
Tests for POST /api/v1/auth/token
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_login_success(client, registered_user):
    resp = await client.post(
        "/api/v1/auth/token",
        json={"email": "lama@rigpa.test", "password": "correct-horse-battery"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["token_type"] == "bearer"
    assert len(data["access_token"]) > 20
    assert data["expires_in"] > 0


@pytest.mark.asyncio
async def test_login_wrong_password(client, registered_user):
    resp = await client.post(
        "/api/v1/auth/token",
        json={"email": "lama@rigpa.test", "password": "wrong-password"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_email(client):
    resp = await client.post(
        "/api/v1/auth/token",
        json={"email": "nobody@rigpa.test", "password": "correct-horse-battery"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_case_insensitive_email(client, registered_user):
    """Login must work regardless of email case."""
    resp = await client.post(
        "/api/v1/auth/token",
        json={"email": "LAMA@RIGPA.TEST", "password": "correct-horse-battery"},
    )
    assert resp.status_code == 200
