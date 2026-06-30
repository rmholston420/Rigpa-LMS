"""
Tests for domains/goals/adapters.py.
Only MockAdapter and get_adapter() are exercised under normal test conditions.
LLMAdapter, WebSearchAdapter, and MemoryAdapter.run() hit real external services
and are marked # pragma: no cover in the source.
"""
from __future__ import annotations

import inspect

import pytest

from rigpa_lms.domains.goals.adapters import (
    ADAPTER_REGISTRY,
    BaseAdapter,
    CodeAdapter,
    MockAdapter,
    get_adapter,
)


# ── BaseAdapter ───────────────────────────────────────────────────────────────

def test_base_adapter_is_abstract():
    assert inspect.isabstract(BaseAdapter)


def test_base_adapter_default_name():
    assert BaseAdapter.name == "base"


# ── MockAdapter ───────────────────────────────────────────────────────────────

def test_mock_adapter_name():
    assert MockAdapter().name == "mock"


@pytest.mark.asyncio
async def test_mock_adapter_run_echo():
    result = await MockAdapter().run({"key": "value", "n": 42})
    assert result["mock"] is True
    assert result["echo"] == {"key": "value", "n": 42}


@pytest.mark.asyncio
async def test_mock_adapter_empty_input():
    result = await MockAdapter().run({})
    assert result["mock"] is True
    assert result["echo"] == {}


@pytest.mark.asyncio
async def test_mock_adapter_nested_input():
    data = {"nested": {"deep": [1, 2, 3]}}
    result = await MockAdapter().run(data)
    assert result["echo"] == data


# ── ADAPTER_REGISTRY ─────────────────────────────────────────────────────────

def test_registry_contains_all_adapters():
    for key in ("mock", "llm", "web_search", "memory", "code"):
        assert key in ADAPTER_REGISTRY


def test_registry_values_are_classes():
    for name, cls in ADAPTER_REGISTRY.items():
        assert inspect.isclass(cls), f"{name} should be a class"


def test_registry_all_subclass_base_adapter():
    for name, cls in ADAPTER_REGISTRY.items():
        assert issubclass(cls, BaseAdapter), f"{name} must subclass BaseAdapter"


# ── get_adapter ───────────────────────────────────────────────────────────────

def test_get_adapter_mock_returns_mock():
    adapter = get_adapter("mock")
    assert isinstance(adapter, MockAdapter)


def test_get_adapter_unknown_raises_value_error():
    with pytest.raises(ValueError, match="Unknown adapter"):
        get_adapter("does_not_exist_xyz")


def test_get_adapter_returns_new_instance_each_call():
    assert get_adapter("mock") is not get_adapter("mock")


def test_get_adapter_code_returns_code_adapter():
    assert isinstance(get_adapter("code"), CodeAdapter)


# ── CodeAdapter ───────────────────────────────────────────────────────────────

def test_code_adapter_name():
    assert CodeAdapter().name == "code"


@pytest.mark.asyncio
async def test_code_adapter_stdout():
    result = await CodeAdapter().run({"code": "print('hello rigpa')", "timeout": 15})
    assert result["returncode"] == 0
    assert "hello rigpa" in result["stdout"]


@pytest.mark.asyncio
async def test_code_adapter_stderr():
    result = await CodeAdapter().run(
        {"code": "import sys; sys.stderr.write('warn\\n')"}
    )
    assert "warn" in result["stderr"]


@pytest.mark.asyncio
async def test_code_adapter_nonzero_exit():
    result = await CodeAdapter().run({"code": "raise SystemExit(2)"})
    assert result["returncode"] == 2


@pytest.mark.asyncio
async def test_code_adapter_empty_code():
    result = await CodeAdapter().run({"code": ""})
    assert result["returncode"] == 0
    assert result["stdout"] == ""


@pytest.mark.asyncio
async def test_code_adapter_syntax_error_nonzero():
    result = await CodeAdapter().run({"code": "def ("})
    assert result["returncode"] != 0
