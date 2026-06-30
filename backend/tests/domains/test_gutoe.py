"""Tests for domains/gutoe/ — axioms, verifiers, engine, pipeline, synthesizer."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.gutoe.axioms import (
    AXIOM_REGISTRY,
    Axiom,
    get_axiom,
    list_axioms,
)
from rigpa_lms.domains.gutoe.verifiers import VerificationResult, verify_propositions
from rigpa_lms.domains.gutoe.engine import GutoeContext, GutoeEngine, GutoeResult


# ── Axiom dataclass ───────────────────────────────────────────────────────────

def test_axiom_creation():
    ax = Axiom(id="test", name="Test Axiom", statement="This is a test.")
    assert ax.id == "test"
    assert ax.domain == "universal"
    assert ax.weight == 1.0
    assert ax.metadata == {}


def test_axiom_custom_fields():
    ax = Axiom(id="x", name="X", statement="s", domain="logic", weight=0.5)
    assert ax.domain == "logic"
    assert ax.weight == 0.5


# ── AXIOM_REGISTRY ────────────────────────────────────────────────────────────

def test_axiom_registry_contains_builtins():
    assert "coherence" in AXIOM_REGISTRY
    assert "parsimony" in AXIOM_REGISTRY
    assert "emergence" in AXIOM_REGISTRY
    assert "reflexivity" in AXIOM_REGISTRY


def test_all_registry_entries_are_axioms():
    for key, val in AXIOM_REGISTRY.items():
        assert isinstance(val, Axiom)
        assert val.id == key


# ── get_axiom ─────────────────────────────────────────────────────────────────

def test_get_axiom_known():
    ax = get_axiom("coherence")
    assert ax.name == "Principle of Coherence"


def test_get_axiom_unknown_raises():
    with pytest.raises(KeyError, match="Unknown axiom"):
        get_axiom("nonexistent_axiom")


# ── list_axioms ───────────────────────────────────────────────────────────────

def test_list_axioms_returns_all():
    axioms = list_axioms()
    assert len(axioms) == len(AXIOM_REGISTRY)
    for ax in axioms:
        assert isinstance(ax, Axiom)


# ── verify_propositions ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_verify_propositions_empty():
    results = await verify_propositions([], list_axioms())
    assert results == []


@pytest.mark.asyncio
async def test_verify_propositions_no_axioms():
    results = await verify_propositions(["Some proposition here"], [])
    assert results == []


@pytest.mark.asyncio
async def test_verify_propositions_one_prop_all_axioms():
    axioms = list_axioms()
    results = await verify_propositions(["A test proposition"], axioms)
    assert len(results) == len(axioms)
    for r in results:
        assert isinstance(r, VerificationResult)
        assert r.proposition == "A test proposition"
        assert 0.0 <= r.score <= 1.0
        assert isinstance(r.passed, bool)


@pytest.mark.asyncio
async def test_verify_propositions_multiple_props():
    axioms = list_axioms()
    props = ["Prop A", "Prop B", "Prop C"]
    results = await verify_propositions(props, axioms)
    assert len(results) == len(props) * len(axioms)


@pytest.mark.asyncio
async def test_verify_long_proposition_scores_higher():
    axiom = get_axiom("coherence")
    short_results = await verify_propositions(["x"], [axiom])
    long_results = await verify_propositions(
        ["A" * 200], [axiom]
    )
    assert long_results[0].score >= short_results[0].score


# ── GutoeContext ──────────────────────────────────────────────────────────────

def test_gutoe_context_defaults():
    ctx = GutoeContext()
    assert ctx.propositions == []
    assert ctx.active_axioms == []
    assert ctx.metadata == {}
    assert ctx.run_id is not None


def test_gutoe_context_with_data():
    ctx = GutoeContext(
        propositions=["P1", "P2"],
        metadata={"source": "test"},
    )
    assert len(ctx.propositions) == 2
    assert ctx.metadata["source"] == "test"


# ── GutoeEngine ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_engine_run_empty_propositions():
    engine = GutoeEngine()
    ctx = GutoeContext(propositions=[])
    result = await engine.run(ctx)
    assert isinstance(result, GutoeResult)
    assert result.passed is True  # vacuously true
    assert result.synthesis["total"] == 0


@pytest.mark.asyncio
async def test_engine_run_with_propositions():
    engine = GutoeEngine()
    ctx = GutoeContext(propositions=["The sky is blue.", "Water flows downhill."])
    result = await engine.run(ctx)
    assert result.run_id == ctx.run_id
    assert isinstance(result.synthesis, dict)
    assert "score" in result.synthesis
    assert "total" in result.synthesis


@pytest.mark.asyncio
async def test_engine_run_synthesis_totals_match():
    engine = GutoeEngine()
    axioms = list_axioms()
    ctx = GutoeContext(propositions=["Test prop"], active_axioms=axioms)
    result = await engine.run(ctx)
    assert result.synthesis["passed"] + result.synthesis["failed"] == result.synthesis["total"]


@pytest.mark.asyncio
async def test_engine_custom_axioms():
    custom = [Axiom(id="custom", name="Custom", statement="Custom axiom.", weight=0.1)]
    engine = GutoeEngine(axioms=custom)
    ctx = GutoeContext(propositions=["Any prop"])
    result = await engine.run(ctx)
    # With very low weight threshold, should pass
    assert result.synthesis["total"] == 1


@pytest.mark.asyncio
async def test_engine_result_completed_at_set():
    engine = GutoeEngine()
    ctx = GutoeContext(propositions=["Check timestamps."])
    result = await engine.run(ctx)
    assert result.completed_at is not None
