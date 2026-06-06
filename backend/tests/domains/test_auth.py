"""Integration tests for the auth domain (/api/v1/auth/*).

All requests go through the full FastAPI stack against the in-memory SQLite
database provided by the ``client`` fixture.

Passwords use "Secure1pass!" pattern — meets the 8-char/uppercase/digit policy.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient


REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
ME_URL = "/api/v1/auth/me"


def _unique_user() -> dict:
    """Generate a unique user payload so tests do not collide."""
    uid = uuid.uuid4().hex[:8]
    return {
        "email": f"user-{uid}@example.com",
        "username": f"user{uid}",
        "password": "Secure1pass!",
    }


@pytest.mark.asyncio
async def test_register_user(client: AsyncClient):
    payload = _unique_user()
    resp = await client.post(REGISTER_URL, json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["email"] == payload["email"]
    assert data["username"] == payload["username"]
    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_register_duplicate_email_fails(client: AsyncClient):
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)
    resp = await client.post(REGISTER_URL, json=payload)
    assert resp.status_code in (400, 409), resp.text


@pytest.mark.asyncio
async def test_login_returns_access_token(client: AsyncClient):
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)
    resp = await client.post(
        LOGIN_URL,
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"].lower() == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password_fails(client: AsyncClient):
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)
    resp = await client.post(
        LOGIN_URL,
        json={"email": payload["email"], "password": "WrongPass1!"},
    )
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_login_unknown_email_fails(client: AsyncClient):
    resp = await client.post(
        LOGIN_URL,
        json={"email": "nobody@example.com", "password": "SomePass1!"},
    )
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_protected_route_requires_token(client: AsyncClient):
    resp = await client.get(ME_URL)
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_protected_route_with_valid_token(client: AsyncClient):
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)
    login_resp = await client.post(
        LOGIN_URL,
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login_resp.status_code == 200, login_resp.text
    token = login_resp.json()["access_token"]
    me_resp = await client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200, me_resp.text
    assert me_resp.json()["email"] == payload["email"]


@pytest.mark.asyncio
async def test_protected_route_with_invalid_token(client: AsyncClient):
    resp = await client.get(
        ME_URL,
        headers={"Authorization": "Bearer this.is.not.valid"},
    )
    assert resp.status_code == 401, resp.text
