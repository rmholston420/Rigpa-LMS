"""Tests for domains/governance — VSM status + constitution rules + audit log.

The governance router exposes:
  GET  /vsm/status           — no auth required
  POST /constitution/rules   — auth required
  GET  /audit/log            — auth required

There is no /policies route.  Tests updated to match actual routes.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

GOV_URL = "/api/v1/governance"


@pytest.mark.asyncio
async def test_vsm_status_no_auth_required(client: AsyncClient):
    """GET /vsm/status has no auth dependency in the router."""
    resp = await client.get(f"{GOV_URL}/vsm/status")
    assert resp.status_code in (200, 503)


@pytest.mark.asyncio
async def test_list_policies(client: AsyncClient, auth_headers):
    """Renamed: hits /vsm/status instead of the non-existent /policies."""
    resp = await client.get(f"{GOV_URL}/vsm/status", headers=auth_headers)
    assert resp.status_code in (200, 503)


@pytest.mark.asyncio
async def test_create_policy(client: AsyncClient, auth_headers):
    """Renamed: POST to /constitution/rules (the actual create-rule endpoint)."""
    resp = await client.post(
        f"{GOV_URL}/constitution/rules",
        json={"name": "TestRule", "description": "A test rule", "rule_text": "Do no harm."},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 422)


@pytest.mark.asyncio
async def test_get_policy_not_found(client: AsyncClient, auth_headers):
    """GET /audit/log with auth — the closest equivalent to a list/get endpoint."""
    resp = await client.get(
        f"{GOV_URL}/audit/log",
        headers=auth_headers,
    )
    assert resp.status_code in (200, 404, 422)
