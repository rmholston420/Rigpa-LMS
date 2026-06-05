"""
Tests for domains/practice.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth_headers(client: AsyncClient) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": "p@rigpa.local", "username": "puser", "password": "pw"},
    )
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "p@rigpa.local", "password": "pw"},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio
async def test_create_and_list_sessions(client: AsyncClient) -> None:
    headers = await _auth_headers(client)
    r = await client.post(
        "/api/v1/practice/sessions",
        json={"practice_type": "dzogchen", "duration_minutes": 30},
        headers=headers,
    )
    assert r.status_code == 201
    assert r.json()["practice_type"] == "dzogchen"

    r2 = await client.get("/api/v1/practice/sessions", headers=headers)
    assert r2.status_code == 200
    assert len(r2.json()) >= 1


@pytest.mark.asyncio
async def test_stats(client: AsyncClient) -> None:
    headers = await _auth_headers(client)
    await client.post(
        "/api/v1/practice/sessions",
        json={"practice_type": "tonglen", "duration_minutes": 20},
        headers=headers,
    )
    r = await client.get("/api/v1/practice/stats", headers=headers)
    assert r.status_code == 200
    assert r.json()["total_sessions"] >= 1
