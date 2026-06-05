"""
Tests: POST /api/v1/auth/register
"""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_register_success(http_client):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "new@rigpa.test",
            "username": "newuser",
            "password": "Secure123!",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "new@rigpa.test"
    assert data["username"] == "newuser"
    assert "id" in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_register_duplicate_email(http_client, existing_user):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "lama@rigpa.test",
            "username": "differentuser",
            "password": "Secure123!",
        },
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_register_duplicate_username(http_client, existing_user):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "other@rigpa.test",
            "username": "lama",
            "password": "Secure123!",
        },
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_register_weak_password_no_uppercase(http_client):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@rigpa.test",
            "username": "weakuser",
            "password": "alllower123",
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_weak_password_no_digit(http_client):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak2@rigpa.test",
            "username": "weakuser2",
            "password": "NoDigitsHere!",
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_invalid_email(http_client):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "not-an-email",
            "username": "user3",
            "password": "Secure123!",
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_username_too_short(http_client):
    resp = await http_client.post(
        "/api/v1/auth/register",
        json={
            "email": "short@rigpa.test",
            "username": "ab",
            "password": "Secure123!",
        },
    )
    assert resp.status_code == 422
