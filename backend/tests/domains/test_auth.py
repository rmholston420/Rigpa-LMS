"""Integration tests for the auth domain (/api/v1/auth/*).

All requests go through the full FastAPI stack against the in-memory SQLite
database provided by the ``client`` fixture.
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
        "username": f"user_{uid}",
        "password": "securepassword123",
    }


@pytest.mark.asyncio
async def test_register_user(client: AsyncClient):
    """POST /register must return 201 and echo back the email."""
    payload = _unique_user()
    resp = await client.post(REGISTER_URL, json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["email"] == payload["email"]
    assert data["username"] == payload["username"]
    # Password must never be echoed back
    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_register_duplicate_email_fails(client: AsyncClient):
    """Re-registering the same email must return 400 or 409."""
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)
    resp = await client.post(REGISTER_URL, json=payload)
    assert resp.status_code in (400, 409), resp.text


@pytest.mark.asyncio
async def test_login_returns_access_token(client: AsyncClient):
    """POST /login with valid credentials must return an access_token."""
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
    """Incorrect password must return 401."""
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)

    resp = await client.post(
        LOGIN_URL,
        json={"email": payload["email"], "password": "wrongpassword!"},
    )
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_login_unknown_email_fails(client: AsyncClient):
    """Logging in with an unknown email must return 401 (no user enumeration).

    Uses example.com — an IANA-reserved domain that Pydantic's EmailStr
    accepts as syntactically valid, ensuring the request reaches the auth
    handler (not rejected at 422 by the schema validator).
    """
    resp = await client.post(
        LOGIN_URL,
        json={"email": "nobody@example.com", "password": "password"},
    )
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_protected_route_requires_token(client: AsyncClient):
    """GET /me without an Authorization header must return 401."""
    resp = await client.get(ME_URL)
    assert resp.status_code == 401, resp.text


@pytest.mark.asyncio
async def test_protected_route_with_valid_token(client: AsyncClient):
    """GET /me with a valid token must return the authenticated user's info."""
    payload = _unique_user()
    await client.post(REGISTER_URL, json=payload)

    login_resp = await client.post(
        LOGIN_URL,
        json={"email": payload["email"], "password": payload["password"]},
    )
    token = login_resp.json()["access_token"]

    me_resp = await client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200, me_resp.text
    assert me_resp.json()["email"] == payload["email"]


@pytest.mark.asyncio
async def test_protected_route_with_invalid_token(client: AsyncClient):
    """A deliberately malformed token must yield 401."""
    resp = await client.get(
        ME_URL,
        headers={"Authorization": "Bearer this.is.not.valid"},
    )
    assert resp.status_code == 401, resp.text
