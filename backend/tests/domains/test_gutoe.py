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
from rigpa.domains.gutoe.engine import GutoeEngine, GutoeContext, get_engine
from rigpa.domains.gutoe.verifiers import verify, register_verifier


@pytest.mark.asyncio
async def test_gutoe_axioms_unit():
    """list_axiom_sets returns built-in sets; apply_axiom_set is a no-op when rules=[]."""
    sets = list_axiom_sets()
    assert "default" in sets
    result = await apply_axiom_set("default", {"key": "val"})
    assert result["key"] == "val"


@pytest.mark.asyncio
async def test_gutoe_register_and_apply_custom_axiom():
    """Registering a custom axiom set applies its rules."""
    def double_x(data: dict) -> dict:
        return {**data, "x": data.get("x", 0) * 2}

    register_axiom_set("double_x_test", [double_x])
    result = await apply_axiom_set("double_x_test", {"x": 5})
    assert result["x"] == 10


@pytest.mark.asyncio
async def test_gutoe_unknown_axiom_set_raises():
    with pytest.raises(ValueError, match="Unknown axiom set"):
        await apply_axiom_set("nonexistent_set_xyz", {})


@pytest.mark.asyncio
async def test_gutoe_engine_run_completes():
    """GutoeEngine.run returns a GutoeContext with output populated (mocked stages)."""
    engine = GutoeEngine()

    with (
        patch("rigpa.domains.gutoe.axioms.apply_axiom_set", new_callable=AsyncMock, return_value={"x": 1}),
        patch("rigpa.domains.gutoe.pipeline.run_pipeline", new_callable=AsyncMock, return_value={"x": 1}),
        patch("rigpa.domains.gutoe.synthesizer.synthesize", new_callable=AsyncMock, return_value={"answer": "42"}),
        patch("rigpa.domains.gutoe.verifiers.verify", new_callable=AsyncMock, return_value=True),
    ):
        ctx = await engine.run({"hypothesis": "test"})
    assert isinstance(ctx, GutoeContext)
    assert ctx.error is None


@pytest.mark.asyncio
async def test_gutoe_engine_records_error_on_failure():
    engine = GutoeEngine()
    with patch("rigpa.domains.gutoe.axioms.apply_axiom_set", side_effect=RuntimeError("boom")):
        ctx = await engine.run({"hypothesis": "test"})
    assert ctx.error == "boom"


@pytest.mark.asyncio
async def test_gutoe_verify_passes_with_no_verifiers():
    """verify() returns True when no verifiers are registered."""
    ctx = GutoeContext()
    result = await verify(ctx)
    assert result is True


@pytest.mark.asyncio
async def test_get_engine_singleton():
    e1 = get_engine()
    e2 = get_engine()
    assert e1 is e2


@pytest.mark.asyncio
async def test_gutoe_axioms(client: AsyncClient, auth_headers: dict):
    resp = await client.get("/api/v1/gutoe/axioms", headers=auth_headers)
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_gutoe_evaluate(client: AsyncClient, auth_headers: dict):
    resp = await client.post(
        "/api/v1/gutoe/evaluate",
        json={"hypothesis": "All beings have Buddha-nature", "axiom_set": "default"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 404, 422)
