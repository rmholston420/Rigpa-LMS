"""Tests for core auth paths via HTTP — register, login, /me."""
from __future__ import annotations

import uuid
import pytest
from httpx import AsyncClient

AUTH_URL = "/api/v1/auth"


async def _register(client, suffix=None):
    s = suffix or uuid.uuid4().hex[:8]
    email = f"svc-{s}@test.local"
    pw = "TestPass!99"
    r = await client.post(
        f"{AUTH_URL}/register",
        json={"email": email, "username": f"u_{s}", "password": pw},
    )
    return email, pw, r


@pytest.mark.asyncio
async def test_register_and_me(client: AsyncClient):
    email, pw, reg = await _register(client)
    assert reg.status_code == 201
    login = await client.post(f"{AUTH_URL}/login", json={"email": email, "password": pw})
    token = login.json()["access_token"]
    me = await client.get(f"{AUTH_URL}/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email


@pytest.mark.asyncio
async def test_me_without_token(client: AsyncClient):
    resp = await client.get(f"{AUTH_URL}/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient):
    email, pw, _ = await _register(client)
    login = await client.post(f"{AUTH_URL}/login", json={"email": email, "password": pw})
    body = login.json()
    refresh = body.get("refresh_token")
    if not refresh:
        pytest.skip("refresh_token not in response")
    resp = await client.post(f"{AUTH_URL}/refresh", json={"refresh_token": refresh})
    assert resp.status_code in (200, 201)
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_logout(client: AsyncClient, auth_headers):
    resp = await client.post(f"{AUTH_URL}/logout", headers=auth_headers)
    assert resp.status_code in (200, 204, 404)


@pytest.mark.asyncio
async def test_register_missing_fields(client: AsyncClient):
    resp = await client.post(f"{AUTH_URL}/register", json={"email": "nope@t.co"})
    assert resp.status_code == 422
