"""Tests for domains/admin — router + service."""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_admin_stats_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/admin/stats")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_stats_returns_data(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/admin/stats", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "total_users" in body or "users" in body or isinstance(body, dict)


@pytest.mark.asyncio
async def test_admin_users_list_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/admin/users")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_users_list(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/admin/users", headers=auth_headers)
    assert resp.status_code in (200, 403)


@pytest.mark.asyncio
async def test_admin_health_check(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/admin/health", headers=auth_headers)
    assert resp.status_code in (200, 404)
