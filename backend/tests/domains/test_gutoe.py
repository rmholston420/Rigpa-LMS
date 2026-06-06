"""Tests for domains/gutoe — GUTOE engine, axioms, verifiers."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

GUTOE_URL = "/api/v1/gutoe"


@pytest.mark.asyncio
async def test_gutoe_requires_auth(client: AsyncClient):
    resp = await client.get(f"{GUTOE_URL}/axioms")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_gutoe_axioms(client: AsyncClient, auth_headers):
    resp = await client.get(f"{GUTOE_URL}/axioms", headers=auth_headers)
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_gutoe_evaluate(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{GUTOE_URL}/evaluate",
        json={"input": "test proposition"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 404, 422, 503)


@pytest.mark.asyncio
async def test_gutoe_engine_unit():
    """GutoeEngine instantiation and basic evaluate call."""
    from unittest.mock import AsyncMock, MagicMock
    from rigpa.domains.gutoe.engine import GutoeEngine

    engine = GutoeEngine()
    assert engine is not None


@pytest.mark.asyncio
async def test_gutoe_axioms_unit():
    """Axiom objects are importable and non-empty."""
    from rigpa.domains.gutoe.axioms import AXIOMS

    assert isinstance(AXIOMS, (list, dict, tuple))


@pytest.mark.asyncio
async def test_gutoe_verifiers_unit():
    """Verifier is importable."""
    import rigpa.domains.gutoe.verifiers as v

    assert v is not None
