"""Gated tests that exercise the real :class:`LiveEmbeddingService`.

These tests download real model weights (fastembed ~90 MB, ColBERT-v2
~440 MB on first run) and run actual inference. They are gated behind
``PHASE_4_LIVE_MODEL=1`` in the env so:

- Sandbox / offline CI never touches them (they auto-skip).
- Colossus CI opts in explicitly by setting the env var + installing
  the ``live`` extra (``uv sync --project . --extra live`` or the
  workspace equivalent).

The service under test satisfies the frozen ``EmbeddingService``
Protocol from PR #11 — the assertion is done via structural
``getattr`` checks instead of ``isinstance`` because the Protocol
module lives in Knowsys and we want to keep this test file free of
cross-plugin imports (ADR-007). Structural-conformance-under-Protocol
is already covered by ``test_local_embedding_service.py`` for the hash
backend; the live backend duplicates the same method surface.
"""

from __future__ import annotations

import math
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("PHASE_4_LIVE_MODEL") != "1",
    reason="PHASE_4_LIVE_MODEL != 1; skipping live embedding tests.",
)


# All imports of the live-backend module happen inside the fixtures and
# tests below so a base install without the ``live`` extra doesn't
# ImportError at collection time (pytest would still collect the
# module and try to import it before checking the pytestmark).


@pytest.fixture(scope="module")
def live_service():  # type: ignore[no-untyped-def]
    """Construct a shared :class:`LiveEmbeddingService` for the module.

    Construction is cheap — model weights are only downloaded on the
    first ``embed`` / ``embed_tokens`` call. Scoping to ``module`` lets
    the six tests share the (potentially) downloaded artefacts.
    """
    from rigpa_gnosis.services.live_embedding import LiveEmbeddingService

    return LiveEmbeddingService()


def test_construction_is_lazy(live_service) -> None:  # type: ignore[no-untyped-def]
    """Merely constructing the service must not download weights."""
    desc = live_service.describe()
    assert desc["backend"] == "live"
    assert desc["dense_loaded"] is False
    assert desc["colbert_loaded"] is False


@pytest.mark.asyncio
async def test_embed_returns_768_dim_vector(live_service) -> None:  # type: ignore[no-untyped-def]
    """First embed call triggers the dense download and returns a 768-vector.

    The frozen Protocol takes a ``list[str]`` and returns one vector per
    input, so we assert on ``result[0]``.
    """
    result = await live_service.embed(["hello world"])
    assert isinstance(result, list)
    assert len(result) == 1
    vec = result[0]
    assert len(vec) == 768
    assert all(isinstance(x, float) for x in vec)
    assert all(math.isfinite(x) for x in vec)
    # Post-call state check.
    assert live_service.describe()["dense_loaded"] is True


@pytest.mark.asyncio
async def test_embed_batches_preserve_order(live_service) -> None:  # type: ignore[no-untyped-def]
    """A multi-element batch yields one 768-vector per input, in order."""
    result = await live_service.embed(["first document", "second document"])
    assert len(result) == 2
    assert all(len(v) == 768 for v in result)


@pytest.mark.asyncio
async def test_embed_is_deterministic_for_identical_inputs(live_service) -> None:  # type: ignore[no-untyped-def]
    """fastembed is deterministic — two calls with the same input agree."""
    a = (await live_service.embed(["determinism check"]))[0]
    b = (await live_service.embed(["determinism check"]))[0]
    # Cosine similarity should be effectively 1.
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    cos = dot / (norm_a * norm_b)
    assert cos > 0.9999, f"expected ~1.0 cosine, got {cos}"


@pytest.mark.asyncio
async def test_embed_tokens_returns_128_dim_rows(live_service) -> None:  # type: ignore[no-untyped-def]
    """ColBERT-v2 emits one 128-dim row per token (per input string)."""
    result = await live_service.embed_tokens(["late-interaction rerank test"])
    assert isinstance(result, list)
    assert len(result) == 1
    rows = result[0]
    assert len(rows) >= 1
    for row in rows:
        assert isinstance(row, list)
        assert len(row) == 128
        assert all(isinstance(x, float) for x in row)
    assert live_service.describe()["colbert_loaded"] is True


@pytest.mark.asyncio
async def test_embed_tokens_empty_input_returns_empty_list(live_service) -> None:  # type: ignore[no-untyped-def]
    """Empty / whitespace-only input yields an empty token list for that slot."""
    assert await live_service.embed_tokens([""]) == [[]]
    assert await live_service.embed_tokens(["   "]) == [[]]


def test_satisfies_embedding_service_protocol_shape(live_service) -> None:  # type: ignore[no-untyped-def]
    """Structural check for Protocol conformance without importing Knowsys.

    The frozen Protocol declares async ``embed`` and ``embed_tokens``
    plus the four scalar constants (dim / model). We check the method
    surface here; constant values are cross-checked by
    ``test_constants_match_protocol`` in the hash-backend test file,
    and both backends share the same constants module.
    """
    assert callable(getattr(live_service, "embed", None))
    assert callable(getattr(live_service, "embed_tokens", None))
    assert callable(getattr(live_service, "describe", None))
