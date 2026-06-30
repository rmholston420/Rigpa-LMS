"""
Integration tests for auth domain — register, login, me.
All emails use @example.com.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_and_login(http_client) -> None:
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={"email": "test@example.com", "username": "testuser", "password": "S3cur3Pass1!"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "test@example.com"
    assert "hashed_password" not in data

    resp = await http_client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "S3cur3Pass1!"},
    )
    assert resp.status_code == 200
    token_data = resp.json()
    assert "access_token" in token_data

    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    resp = await http_client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "testuser"


@pytest.mark.asyncio
async def test_duplicate_registration(http_client) -> None:
    payload = {"email": "dup2@example.com", "username": "dupuser2", "password": "Pass123!"}
    await http_client.post("/api/v1/auth/register", json=payload)
    resp = await http_client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_invalid_login(http_client) -> None:
    resp = await http_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    assert resp.status_code == 401
