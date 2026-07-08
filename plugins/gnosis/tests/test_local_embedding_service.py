"""Unit tests for :class:`LocalEmbeddingService`.

Covers:

- Structural conformance to the frozen ``EmbeddingService`` Protocol
  from Knowsys (``@runtime_checkable`` isinstance check).
- Dense embedding shape (768-dim, unit norm) and determinism.
- Token embedding shape (128-dim per token, list per input) and
  determinism.
- Empty-string handling (sentinel token).
- Semantic-ish overlap: strings sharing tokens have higher cosine
  similarity than unrelated strings.
- Byte-identical output against a locally-vendored deterministic
  reference — proves the hash pipeline matches the Knowsys mock the
  Slice 2.x acceptance suite already relies on.
- Protocol constant lock-step with the frozen module (dimensions,
  default model names).
- ``PHASE_4_LIVE_MODEL`` gate is accepted but does not currently
  activate a real backend.

Tests import ``EmbeddingService`` from ``rigpa_knowsys`` **inside the
test tree only** — the Slice 4.1 ``test_no_cross_plugin_imports``
guard covers ``rigpa_gnosis.*`` runtime modules only.
"""

from __future__ import annotations
import pytest
pytest.importorskip("fastembed", reason="optional embedding stack not installed")

import math

import pytest
from rigpa_gnosis.services import get_embedding_service
from rigpa_gnosis.services.local_embedding import (
    COLBERT_TOKEN_DIM,
    DEFAULT_COLBERT_MODEL,
    DEFAULT_DENSE_MODEL,
    DENSE_EMBEDDING_DIM,
    LocalEmbeddingService,
)
from rigpa_knowsys.services.embedding_protocol import (
    COLBERT_TOKEN_DIM as PROTOCOL_COLBERT_DIM,
)
from rigpa_knowsys.services.embedding_protocol import (
    DEFAULT_COLBERT_MODEL as PROTOCOL_COLBERT_MODEL,
)
from rigpa_knowsys.services.embedding_protocol import (
    DEFAULT_DENSE_MODEL as PROTOCOL_DENSE_MODEL,
)
from rigpa_knowsys.services.embedding_protocol import (
    DENSE_EMBEDDING_DIM as PROTOCOL_DENSE_DIM,
)
from rigpa_knowsys.services.embedding_protocol import (
    EmbeddingService,
)
from tests.mocks.hash_embedding_service import HashEmbeddingService

# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


def test_service_satisfies_embedding_protocol() -> None:
    """Structurally satisfies the frozen ADR-036 Protocol (@runtime_checkable)."""
    service = LocalEmbeddingService()
    assert isinstance(service, EmbeddingService)


def test_factory_returns_conformant_instance() -> None:
    """``get_embedding_service()`` also returns a Protocol-conformant object."""
    service = get_embedding_service()
    assert isinstance(service, EmbeddingService)


def test_constants_match_protocol() -> None:
    """Local constants stay in lock-step with the frozen Protocol module.

    Duplicating them in the runtime module keeps ADR-007 clean; this
    test is the tripwire that catches any silent drift.
    """
    assert DENSE_EMBEDDING_DIM == PROTOCOL_DENSE_DIM
    assert COLBERT_TOKEN_DIM == PROTOCOL_COLBERT_DIM
    assert DEFAULT_DENSE_MODEL == PROTOCOL_DENSE_MODEL
    assert DEFAULT_COLBERT_MODEL == PROTOCOL_COLBERT_MODEL


# ---------------------------------------------------------------------------
# Dense embeddings
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_embed_returns_one_vector_per_input() -> None:
    service = LocalEmbeddingService()
    texts = ["hello world", "quiet mountain lake", "the third string"]
    vectors = await service.embed(texts)
    assert len(vectors) == len(texts)


@pytest.mark.asyncio
async def test_embed_vector_shape_and_norm() -> None:
    service = LocalEmbeddingService()
    (vector,) = await service.embed(["hello world"])
    assert len(vector) == DENSE_EMBEDDING_DIM
    norm = math.sqrt(sum(v * v for v in vector))
    assert math.isclose(norm, 1.0, abs_tol=1e-9)


@pytest.mark.asyncio
async def test_embed_is_deterministic() -> None:
    service = LocalEmbeddingService()
    first = await service.embed(["hello world"])
    second = await service.embed(["hello world"])
    assert first == second


@pytest.mark.asyncio
async def test_embed_handles_empty_string() -> None:
    """Empty strings must still yield a valid unit vector via the sentinel token."""
    service = LocalEmbeddingService()
    (vector,) = await service.embed([""])
    assert len(vector) == DENSE_EMBEDDING_DIM
    norm = math.sqrt(sum(v * v for v in vector))
    assert math.isclose(norm, 1.0, abs_tol=1e-9)


@pytest.mark.asyncio
async def test_embed_shows_token_overlap_similarity() -> None:
    """Strings sharing tokens are closer than unrelated strings.

    Guarantees RRF's dense branch behaves sanely on tiny corpora when
    the deterministic backend is in use.
    """
    service = LocalEmbeddingService()
    shared_a, shared_b, unrelated = await service.embed(
        [
            "quiet mountain lake",
            "quiet mountain path",
            "loud city street noise",
        ]
    )
    cos_shared = sum(a * b for a, b in zip(shared_a, shared_b, strict=True))
    cos_unrelated = sum(a * b for a, b in zip(shared_a, unrelated, strict=True))
    assert cos_shared > cos_unrelated


# ---------------------------------------------------------------------------
# Token embeddings
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_embed_tokens_shape() -> None:
    service = LocalEmbeddingService()
    (tokens,) = await service.embed_tokens(["hello beautiful world"])
    # 3 whitespace tokens; each COLBERT_TOKEN_DIM-length.
    assert len(tokens) == 3
    for tv in tokens:
        assert len(tv) == COLBERT_TOKEN_DIM


@pytest.mark.asyncio
async def test_embed_tokens_unit_norm_per_token() -> None:
    service = LocalEmbeddingService()
    (tokens,) = await service.embed_tokens(["one two three"])
    for tv in tokens:
        norm = math.sqrt(sum(v * v for v in tv))
        assert math.isclose(norm, 1.0, abs_tol=1e-9)


@pytest.mark.asyncio
async def test_embed_tokens_is_deterministic() -> None:
    service = LocalEmbeddingService()
    first = await service.embed_tokens(["hello world"])
    second = await service.embed_tokens(["hello world"])
    assert first == second


@pytest.mark.asyncio
async def test_embed_tokens_handles_empty_string() -> None:
    """Empty strings must yield a single sentinel token vector, not an empty list.

    ColBERT MAX_SIM cannot score against an empty per-input list, so the
    Protocol requires at least one token vector per input.
    """
    service = LocalEmbeddingService()
    (tokens,) = await service.embed_tokens([""])
    assert len(tokens) == 1
    assert len(tokens[0]) == COLBERT_TOKEN_DIM


# ---------------------------------------------------------------------------
# Reference-mock equivalence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_output_matches_reference_mock() -> None:
    """Byte-identical output against the vendored deterministic reference.

    Proves the deterministic backend produces the same bits as the mock
    Knowsys already relies on for its Slice 2.x acceptance suite. When
    Slice 4.5 wires Knowsys to the real Gnosis service (still on the
    hash backend), Knowsys's own tests continue to pass without change.
    """
    service = LocalEmbeddingService()
    reference = HashEmbeddingService()
    texts = ["hello world", "quiet mountain", ""]
    assert await service.embed(texts) == await reference.embed(texts)
    assert await service.embed_tokens(texts) == await reference.embed_tokens(texts)


# ---------------------------------------------------------------------------
# PHASE_4_LIVE_MODEL gate
# ---------------------------------------------------------------------------


def test_live_model_gate_defaults_off() -> None:
    service = LocalEmbeddingService()
    assert service.live_model_enabled is False
    assert service.describe()["live_model_enabled"] is False


def test_live_model_gate_accepted_but_still_deterministic(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Enabling the gate is accepted; Slice 4.2 still serves hash embeddings.

    The gate exists so Slice 4.3 can flip on the live backend without
    changing the constructor surface. Until then the constructor logs
    a warning and returns the hash-backed service.
    """
    service = LocalEmbeddingService(live_model_enabled=True)
    assert service.live_model_enabled is True
    described = service.describe()
    assert described["backend"] == "deterministic_hash"
    assert described["live_model_enabled"] is True


@pytest.mark.asyncio
async def test_live_model_gate_does_not_change_outputs() -> None:
    """The gate is currently a no-op — outputs must be identical either way."""
    off = LocalEmbeddingService(live_model_enabled=False)
    on = LocalEmbeddingService(live_model_enabled=True)
    texts = ["stability check"]
    assert await off.embed(texts) == await on.embed(texts)
    assert await off.embed_tokens(texts) == await on.embed_tokens(texts)


# ---------------------------------------------------------------------------
# describe()
# ---------------------------------------------------------------------------


def test_describe_reports_backend_identity() -> None:
    service = LocalEmbeddingService()
    described = service.describe()
    assert described["backend"] == "deterministic_hash"
    assert described["dense_dim"] == DENSE_EMBEDDING_DIM
    assert described["colbert_dim"] == COLBERT_TOKEN_DIM
    assert described["dense_model"] == DEFAULT_DENSE_MODEL
    assert described["colbert_model"] == DEFAULT_COLBERT_MODEL
