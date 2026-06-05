"""
Tests for POST /api/v1/auth/register
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_register_success(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "monk@rigpa.test",
            "display_name": "Test Monk",
            "password": "correct-horse-battery",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "monk@rigpa.test"
    assert data["display_name"] == "Test Monk"
    assert data["is_active"] is True
    assert data["is_superuser"] is False
    assert "id" in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    payload = {
        "email": "dupe@rigpa.test",
        "display_name": "Dupe",
        "password": "correct-horse-battery",
    }
    resp1 = await client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 201

    resp2 = await client.post("/api/v1/auth/register", json=payload)
    assert resp2.status_code == 409
    assert "already registered" in resp2.json()["detail"]


@pytest.mark.asyncio
async def test_register_invalid_email(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "not-an-email",
            "display_name": "Bad",
            "password": "correct-horse-battery",
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_short_password(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "shortpw@rigpa.test",
            "display_name": "Short",
            "password": "abc",
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_email_case_insensitive(client):
    """Emails are normalised to lowercase at storage time."""
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "UPPER@RIGPA.TEST",
            "display_name": "Upper",
            "password": "correct-horse-battery",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["email"] == "upper@rigpa.test"
