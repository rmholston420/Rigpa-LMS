"""
Tests for domains/goals.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth_headers(client: AsyncClient, email: str = "g@rigpa.local") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": email.split("@")[0], "password": "pw"},
    )
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "pw"},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio
async def test_goal_crud(client: AsyncClient) -> None:
    headers = await _auth_headers(client)
    r = await client.post(
        "/api/v1/goals",
        json={"title": "Test goal", "priority": 3},
        headers=headers,
    )
    assert r.status_code == 201
    goal_id = r.json()["id"]

    r2 = await client.get("/api/v1/goals", headers=headers)
    assert r2.status_code == 200
    assert any(g["id"] == goal_id for g in r2.json())

    r3 = await client.get(f"/api/v1/goals/{goal_id}", headers=headers)
    assert r3.status_code == 200

    r4 = await client.delete(f"/api/v1/goals/{goal_id}", headers=headers)
    assert r4.status_code == 204
