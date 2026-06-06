"""Tests for core/auth/middleware — JWT path bypass and enforcement."""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_public_paths_bypass_auth(client: AsyncClient):
    for path in ("/health", "/healthz", "/docs", "/openapi.json"):
        resp = await client.get(path)
        assert resp.status_code != 401, f"{path} should be public"


@pytest.mark.asyncio
async def test_protected_path_without_token(client: AsyncClient):
    resp = await client.get("/api/v1/goals")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_path_with_invalid_token(client: AsyncClient):
    resp = await client.get(
        "/api/v1/goals",
        headers={"Authorization": "Bearer totally.invalid.token"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_path_with_valid_token(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/goals", headers=auth_headers)
    assert resp.status_code == 200
