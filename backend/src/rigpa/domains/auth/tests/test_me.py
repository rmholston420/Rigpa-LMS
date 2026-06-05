"""
Tests: GET /api/v1/auth/me  +  POST /api/v1/auth/change-password
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_me_returns_current_user(http_client, existing_user, auth_headers):
    resp = await http_client.get("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "lama"
    assert data["email"] == "lama@rigpa.test"
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_me_requires_auth(http_client):
    resp = await http_client.get("/api/v1/auth/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_change_password_success(http_client, existing_user, auth_headers):
    resp = await http_client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers,
        json={"current_password": "Rigpa2025!", "new_password": "NewPass999!"},
    )
    assert resp.status_code == 200
    assert resp.json()["message"] == "Password updated successfully."


@pytest.mark.asyncio
async def test_change_password_wrong_current(http_client, existing_user, auth_headers):
    resp = await http_client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers,
        json={"current_password": "wrongpass", "new_password": "NewPass999!"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_change_password_requires_auth(http_client):
    resp = await http_client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "Rigpa2025!", "new_password": "NewPass999!"},
    )
    assert resp.status_code == 401
