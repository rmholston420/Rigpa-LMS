"""Tests for the Magi councillor roster seed loader (Slice 5.2)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from rigpa_magi.plugin import MagiPlugin


def _entry(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "caspar",
        "model": "ollama/llama3.2:3b",
        "system_prompt": "You are Caspar.",
        "weight": 1.0,
        "role": "caspar",
        "tools": [],
        "memory_pointer": None,
        "enabled": True,
    }
    base.update(overrides)
    return base


@pytest.mark.asyncio
async def test_startup_populates_in_memory_roster(plugin: MagiPlugin) -> None:
    await plugin.startup(FastAPI())
    assert len(plugin.councillors) == 3
    assert {c.id for c in plugin.councillors} == {"caspar", "balthasar", "melchior"}
    assert all(c.weight == 1.0 for c in plugin.councillors)


@pytest.mark.asyncio
async def test_startup_health_reports_roster(plugin: MagiPlugin) -> None:
    await plugin.startup(FastAPI())
    health = await plugin.health_check()
    assert health["status"] == "ok"
    assert health["councillors"] == 3


@pytest.mark.asyncio
async def test_shutdown_clears_roster(plugin: MagiPlugin) -> None:
    await plugin.startup(FastAPI())
    await plugin.shutdown()
    assert plugin.councillors == []


def test_seed_prompts_are_verbatim_salvage(plugin: MagiPlugin) -> None:
    """The seeded prompts must match the salvaged rigpa-v0.1 personas."""
    try:
        from rigpa.domains.magi.service import AGENT_PERSONAS
    except ImportError:  # pragma: no cover - salvage source is present in-repo
        pytest.skip("salvage source rigpa.domains.magi.service not importable")

    entries = plugin._load_seed_file(plugin.seeds_path)
    by_id = {e["id"]: e["system_prompt"] for e in entries}
    assert by_id["caspar"] == AGENT_PERSONAS["Caspar"]
    assert by_id["balthasar"] == AGENT_PERSONAS["Balthasar"]
    assert by_id["melchior"] == AGENT_PERSONAS["Melchior"]


def test_disabled_councillor_excluded_from_active() -> None:
    entries = [
        _entry(id="caspar"),
        _entry(id="balthasar", role="balthasar", enabled=False),
    ]
    roster = MagiPlugin._build_roster(entries, max_councillors=9)
    assert len(roster) == 2  # both parsed
    active = [c for c in roster if c.enabled]
    assert [c.id for c in active] == ["caspar"]


def test_max_councillors_cap_enforced() -> None:
    entries = [_entry(id=f"c{i}", role=f"c{i}") for i in range(3)]
    with pytest.raises(ValueError, match="exceed"):
        MagiPlugin._build_roster(entries, max_councillors=2)


def test_disabled_do_not_count_against_cap() -> None:
    entries = [
        _entry(id="c0", role="c0"),
        _entry(id="c1", role="c1"),
        _entry(id="c2", role="c2", enabled=False),
    ]
    roster = MagiPlugin._build_roster(entries, max_councillors=2)
    assert len(roster) == 3


def test_duplicate_id_rejected() -> None:
    entries = [_entry(id="caspar"), _entry(id="caspar")]
    with pytest.raises(ValueError, match="duplicate"):
        MagiPlugin._build_roster(entries, max_councillors=9)


def test_out_of_range_weight_rejected_by_loader() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        MagiPlugin._build_roster([_entry(weight=1.5)], max_councillors=9)
