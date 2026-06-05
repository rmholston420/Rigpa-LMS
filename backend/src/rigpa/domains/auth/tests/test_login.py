"""
Tests: POST /api/v1/auth/token  and  POST /api/v1/auth/login
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_login_by_username_form(http_client, existing_user):
    resp = await http_client.post(
        "/api/v1/auth/token",
        data={"username": "lama", "password": "Rigpa2025!"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert body["user"]["username"] == "lama"


@pytest.mark.asyncio
async def test_login_by_email_form(http_client, existing_user):
    resp = await http_client.post(
        "/api/v1/auth/token",
        data={"username": "lama@rigpa.test", "password": "Rigpa2025!"},
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_login_wrong_password(http_client, existing_user):
    resp = await http_client.post(
        "/api/v1/auth/token",
        data={"username": "lama", "password": "wrongpassword"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_user(http_client):
    resp = await http_client.post(
        "/api/v1/auth/token",
        data={"username": "nobody", "password": "Secure123!"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_json_endpoint(http_client, existing_user):
    resp = await http_client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "lama", "password": "Rigpa2025!"},
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()
