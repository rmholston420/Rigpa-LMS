"""
Tests: GET /api/v1/auth/me  and  PUT /api/v1/auth/me/password
All emails use @example.com.
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_me_returns_current_user(http_client, auth_headers):
    resp = await http_client.get("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "lama@example.com"
    assert data["username"] == "lama"


@pytest.mark.asyncio
async def test_me_requires_auth(http_client):
    resp = await http_client.get("/api/v1/auth/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_change_password_success(http_client, auth_headers):
    resp = await http_client.put(
        "/api/v1/auth/me/password",
        json={"current_password": "Rigpa2025!", "new_password": "NewPass2026!"},
        headers=auth_headers,
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_change_password_wrong_current(http_client, auth_headers):
    resp = await http_client.put(
        "/api/v1/auth/me/password",
        json={"current_password": "WrongPass!", "new_password": "NewPass2026!"},
        headers=auth_headers,
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_change_password_requires_auth(http_client):
    resp = await http_client.put(
        "/api/v1/auth/me/password",
        json={"current_password": "x", "new_password": "y"},
    )
    assert resp.status_code == 401
