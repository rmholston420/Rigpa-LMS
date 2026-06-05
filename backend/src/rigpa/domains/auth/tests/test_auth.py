"""
Tests for domains/auth — registration, login, me, refresh.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_and_login(client: AsyncClient) -> None:
    # Register
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "test@rigpa.local", "username": "testuser", "password": "S3cur3!"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "test@rigpa.local"
    assert "hashed_password" not in data

    # Login
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@rigpa.local", "password": "S3cur3!"},
    )
    assert resp.status_code == 200
    token_data = resp.json()
    assert "access_token" in token_data

    # Get /me
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    resp = await client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "testuser"


@pytest.mark.asyncio
async def test_duplicate_registration(client: AsyncClient) -> None:
    payload = {"email": "dup@rigpa.local", "username": "dupuser", "password": "pass"}
    await client.post("/api/v1/auth/register", json=payload)
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_invalid_login(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@rigpa.local", "password": "wrong"},
    )
    assert resp.status_code == 401
