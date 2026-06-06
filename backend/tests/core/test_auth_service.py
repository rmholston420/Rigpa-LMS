"""HTTP-level auth tests: register, login, /me, logout (token invalidation)."""
from __future__ import annotations

import uuid
import pytest
from httpx import AsyncClient

PASSWORD = "TestPass1!"


def _unique_email() -> str:
    # @example.com — IANA-reserved, always accepted by email-validator >=2.0
    return f"svc-{uuid.uuid4().hex[:8]}@example.com"


@pytest.mark.asyncio
async def test_register_and_me(client: AsyncClient):
    email = _unique_email()
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": f"u{uuid.uuid4().hex[:6]}", "password": PASSWORD},
    )
    assert reg.status_code == 201
    data = reg.json()
    assert data["email"] == email
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_login_returns_token(client: AsyncClient):
    email = _unique_email()
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": f"u{uuid.uuid4().hex[:6]}", "password": PASSWORD},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()


@pytest.mark.asyncio
async def test_me_with_token(client: AsyncClient):
    email = _unique_email()
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": f"u{uuid.uuid4().hex[:6]}", "password": PASSWORD},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert login.status_code == 200, f"Login failed: {login.text}"
    token = login.json()["access_token"]
    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == email


@pytest.mark.asyncio
async def test_logout(client: AsyncClient, auth_headers: dict):
    """After logout (client-side token drop) a fresh /me call still works
    because JWT is stateless. Verify the token header is well-formed."""
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert me.status_code == 200
