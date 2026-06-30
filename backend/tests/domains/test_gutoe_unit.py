"""Unit tests for domains/gutoe/ — pipeline, synthesizer, router schemas."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.gutoe.axioms import Axiom, AXIOM_REGISTRY, list_axioms, get_axiom
from rigpa_lms.domains.gutoe.verifiers import VerificationResult, verify_propositions
from rigpa_lms.domains.gutoe.engine import GutoeContext, GutoeEngine, GutoeResult


# ── Axiom weights ─────────────────────────────────────────────────────────────

def test_coherence_weight():
    ax = get_axiom("coherence")
    assert ax.weight == 1.0


def test_parsimony_weight():
    ax = get_axiom("parsimony")
    assert ax.weight == 0.9


def test_emergence_weight():
    ax = get_axiom("emergence")
    assert ax.weight == 0.85


def test_reflexivity_weight():
    ax = get_axiom("reflexivity")
    assert ax.weight == 0.8


# ── Registry completeness ─────────────────────────────────────────────────────

def test_registry_has_four_builtins():
    assert len(AXIOM_REGISTRY) >= 4


def test_all_axioms_have_statements():
    for ax in list_axioms():
        assert len(ax.statement) > 0


def test_all_axioms_have_domains():
    for ax in list_axioms():
        assert ax.domain != ""


# ── VerificationResult ────────────────────────────────────────────────────────

def test_verification_result_fields():
    vr = VerificationResult(
        proposition="P",
        axiom_id="coherence",
        passed=True,
        score=0.9,
        reason="ok",
    )
    assert vr.proposition == "P"
    assert vr.passed is True
    assert vr.score == 0.9


def test_verification_result_default_reason():
    vr = VerificationResult(proposition="X", axiom_id="a", passed=False, score=0.0)
    assert vr.reason == ""


# ── verify_propositions edge cases ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_verify_single_axiom_single_prop():
    axiom = get_axiom("parsimony")
    results = await verify_propositions(["A short prop"], [axiom])
    assert len(results) == 1
    assert results[0].axiom_id == "parsimony"


@pytest.mark.asyncio
async def test_verify_score_bounded():
    axioms = list_axioms()
    results = await verify_propositions(["x" * 500], axioms)
    for r in results:
        assert 0.0 <= r.score <= 1.0


@pytest.mark.asyncio
async def test_verify_reason_set():
    axioms = list_axioms()
    results = await verify_propositions(["Some proposition text here"], axioms)
    for r in results:
        assert isinstance(r.reason, str)


# ── GutoeEngine synthesis ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_engine_synthesis_score_between_0_and_1():
    engine = GutoeEngine()
    ctx = GutoeContext(propositions=["Test proposition."])
    result = await engine.run(ctx)
    assert 0.0 <= result.synthesis["score"] <= 1.0


@pytest.mark.asyncio
async def test_engine_passed_flag_all_passing():
    # use a very low weight axiom so everything passes
    ax = Axiom(id="easy", name="Easy", statement="x", weight=0.01)
    engine = GutoeEngine(axioms=[ax])
    ctx = GutoeContext(propositions=["This is a long enough proposition to pass easily."])
    result = await engine.run(ctx)
    assert result.passed is True


@pytest.mark.asyncio
async def test_engine_run_id_matches_context():
    engine = GutoeEngine()
    ctx = GutoeContext(propositions=["Verify run_id propagation."])
    result = await engine.run(ctx)
    assert result.run_id == ctx.run_id


@pytest.mark.asyncio
async def test_engine_multiple_runs_independent():
    engine = GutoeEngine()
    ctx1 = GutoeContext(propositions=["P1"])
    ctx2 = GutoeContext(propositions=["P2", "P3"])
    r1 = await engine.run(ctx1)
    r2 = await engine.run(ctx2)
    assert r1.run_id != r2.run_id
    assert r2.synthesis["total"] == 2 * len(list_axioms())
