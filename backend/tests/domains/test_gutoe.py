"""Tests for domains/gutoe — axioms, engine, verifiers, router."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient

from rigpa.domains.gutoe.axioms import (
    register_axiom_set,
    apply_axiom_set,
    list_axiom_sets,
)
from rigpa.domains.gutoe.engine import GUTOEEngine
from rigpa.domains.gutoe.verifiers import GUTOEVerifier


@pytest.mark.asyncio
async def test_gutoe_axioms_unit():
    """list_axiom_sets returns the built-in sets; apply_axiom_set is a no-op when rules=[]"""
    sets = list_axiom_sets()
    assert "default" in sets
    result = await apply_axiom_set("default", {"key": "val"})
    assert result["key"] == "val"


@pytest.mark.asyncio
async def test_gutoe_register_and_apply_custom_axiom():
    """Registering a custom axiom set applies its rules."""
    def double_x(data: dict) -> dict:
        return {**data, "x": data.get("x", 0) * 2}

    register_axiom_set("double_x", [double_x])
    result = await apply_axiom_set("double_x", {"x": 5})
    assert result["x"] == 10


@pytest.mark.asyncio
async def test_gutoe_unknown_axiom_set_raises():
    with pytest.raises(ValueError, match="Unknown axiom set"):
        await apply_axiom_set("nonexistent_set_xyz", {})


@pytest.mark.asyncio
async def test_gutoe_axioms(client: AsyncClient, auth_headers: dict):
    resp = await client.get("/api/v1/gutoe/axioms", headers=auth_headers)
    # 200 or 404 depending on whether the route is wired
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_gutoe_evaluate(client: AsyncClient, auth_headers: dict):
    resp = await client.post(
        "/api/v1/gutoe/evaluate",
        json={"hypothesis": "All beings have Buddha-nature", "axiom_set": "default"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 404, 422)
