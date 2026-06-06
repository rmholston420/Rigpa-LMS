"""
Unit tests for domains/gutoe/ — axioms, pipeline, engine.
Replaces the existing thin test_gutoe.py with comprehensive coverage.
"""
from __future__ import annotations

import pytest

from rigpa.domains.gutoe.axioms import (
    _AXIOM_REGISTRY,
    apply_axiom_set,
    list_axiom_sets,
    register_axiom_set,
)
from rigpa.domains.gutoe.pipeline import (
    _STAGES,
    get_stages,
    register_stage,
    run_pipeline,
)
from rigpa.domains.gutoe.engine import GutoeContext, GutoeEngine, get_engine


# ── list_axiom_sets ───────────────────────────────────────────────────────────

def test_list_axiom_sets_returns_list():
    result = list_axiom_sets()
    assert isinstance(result, list)


def test_list_axiom_sets_contains_default():
    assert "default" in list_axiom_sets()


def test_list_axiom_sets_contains_strict():
    assert "strict" in list_axiom_sets()


def test_list_axiom_sets_contains_permissive():
    assert "permissive" in list_axiom_sets()


# ── apply_axiom_set ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_apply_default_is_passthrough():
    data = {"key": "value", "num": 7}
    result = await apply_axiom_set("default", data)
    assert result == data


@pytest.mark.asyncio
async def test_apply_strict_is_passthrough():
    data = {"a": 1}
    result = await apply_axiom_set("strict", data)
    assert result == data


@pytest.mark.asyncio
async def test_apply_permissive_is_passthrough():
    data = {"b": 2}
    result = await apply_axiom_set("permissive", data)
    assert result == data


@pytest.mark.asyncio
async def test_apply_unknown_set_raises_value_error():
    with pytest.raises(ValueError, match="Unknown axiom set"):
        await apply_axiom_set("nonexistent_abc", {})


@pytest.mark.asyncio
async def test_apply_unknown_set_error_mentions_name():
    with pytest.raises(ValueError, match="nonexistent_xyz"):
        await apply_axiom_set("nonexistent_xyz", {})


# ── register_axiom_set ────────────────────────────────────────────────────────

def test_register_axiom_set_appears_in_list():
    register_axiom_set("unit_test_set", [])
    assert "unit_test_set" in list_axiom_sets()


@pytest.mark.asyncio
async def test_apply_registered_sync_rule():
    register_axiom_set("sync_rule_set", [lambda d: {**d, "flag": True}])
    result = await apply_axiom_set("sync_rule_set", {"x": 0})
    assert result["flag"] is True


@pytest.mark.asyncio
async def test_apply_registered_async_rule():
    async def async_rule(d):
        return {**d, "async_done": True}

    register_axiom_set("async_rule_set", [async_rule])
    result = await apply_axiom_set("async_rule_set", {})
    assert result["async_done"] is True


@pytest.mark.asyncio
async def test_apply_registered_multiple_rules():
    def add_a(d): return {**d, "a": 1}
    def add_b(d): return {**d, "b": 2}
    register_axiom_set("multi_rule_set", [add_a, add_b])
    result = await apply_axiom_set("multi_rule_set", {})
    assert result["a"] == 1
    assert result["b"] == 2


# ── pipeline — get_stages / register_stage ────────────────────────────────────

def test_get_stages_returns_list():
    assert isinstance(get_stages(), list)


def test_register_stage_adds_to_stages():
    before = len(_STAGES)

    async def my_test_stage(ctx):
        return {}

    register_stage(my_test_stage)
    assert len(_STAGES) == before + 1
    _STAGES.pop()  # cleanup


# ── run_pipeline ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_pipeline_empty_stages_returns_intermediate():
    saved = list(_STAGES)
    _STAGES.clear()
    try:
        ctx = GutoeContext(intermediate={"data": 99})
        result = await run_pipeline(ctx)
        assert result == {"data": 99}
    finally:
        _STAGES.extend(saved)


@pytest.mark.asyncio
async def test_run_pipeline_stage_transforms_data():
    saved = list(_STAGES)
    _STAGES.clear()
    try:
        async def double(ctx):
            return {k: v * 2 for k, v in ctx.intermediate.items()}

        _STAGES.append(double)
        ctx = GutoeContext(intermediate={"n": 5})
        result = await run_pipeline(ctx)
        assert result["n"] == 10
    finally:
        _STAGES.clear()
        _STAGES.extend(saved)


# ── GutoeContext dataclass ────────────────────────────────────────────────────

def test_gutoe_context_defaults():
    ctx = GutoeContext()
    assert ctx.axiom_set == "default"
    assert ctx.input_data == {}
    assert ctx.intermediate == {}
    assert ctx.output is None
    assert ctx.verified is False
    assert ctx.error is None


def test_gutoe_context_run_id_is_uuid():
    import uuid
    ctx = GutoeContext()
    assert isinstance(ctx.run_id, uuid.UUID)


def test_gutoe_context_unique_run_ids():
    ids = {GutoeContext().run_id for _ in range(5)}
    assert len(ids) == 5


def test_gutoe_context_custom_axiom_set():
    ctx = GutoeContext(axiom_set="strict")
    assert ctx.axiom_set == "strict"


# ── GutoeEngine ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_engine_run_returns_gutoe_context():
    engine = GutoeEngine()
    ctx = await engine.run({})
    assert isinstance(ctx, GutoeContext)


@pytest.mark.asyncio
async def test_engine_run_no_error():
    engine = GutoeEngine()
    ctx = await engine.run({"input": "test"})
    assert ctx.error is None


@pytest.mark.asyncio
async def test_engine_run_verified_true():
    engine = GutoeEngine()
    ctx = await engine.run({"q": 1})
    assert ctx.verified is True


@pytest.mark.asyncio
async def test_engine_run_output_not_none():
    engine = GutoeEngine()
    ctx = await engine.run({"data": "hello"})
    assert ctx.output is not None


@pytest.mark.asyncio
async def test_engine_run_uses_axiom_set():
    engine = GutoeEngine()
    ctx = await engine.run({}, axiom_set="permissive")
    assert ctx.axiom_set == "permissive"


@pytest.mark.asyncio
async def test_engine_run_input_data_stored():
    engine = GutoeEngine()
    ctx = await engine.run({"key": "rigpa"})
    assert ctx.input_data == {"key": "rigpa"}


# ── get_engine singleton ──────────────────────────────────────────────────────

def test_get_engine_is_singleton():
    assert get_engine() is get_engine()


def test_get_engine_type():
    assert isinstance(get_engine(), GutoeEngine)
