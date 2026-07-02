"""Input-shape contract tests for :class:`LiveEmbeddingService`.

These tests run in the base/sandbox environment — they do **not** import
``fastembed`` / ``colbert-ai`` / ``torch`` and never download model
weights. Instead they inject a fake model object into the lazily-loaded
slot (``_dense_model`` / ``_colbert_model``) that *records exactly what
argument shape it was called with*, then assert the live service forwards
text in the shape the underlying library expects.

Why this file exists (regression guard)
----------------------------------------

Slice 4.5 shipped ``LiveEmbeddingService.embed`` with a single-string
signature (``embed(text: str) -> list[float]``). Knowsys consumes the
service through the frozen ``EmbeddingService`` Protocol, which passes a
``list[str]`` (e.g. ``embed([note.body])``). The old code then re-wrapped
that argument into ``dense.embed([text])`` — producing a **nested**
``[[note.body]]`` — which HuggingFace ``tokenizers`` rejects with::

    TypeError: TextEncodeInput must be Union[TextInputSequence, ...]

Ingest caught this in its graceful guard (``embedding_write_failed``), so
``notes_embeddings`` stayed empty under the live backend and search kept
returning ``degraded: true``. These tests lock the fix: the service must
forward a flat ``list[str]`` (not a bare str, not a nested list) and
consume the fastembed generator into a concrete list.
"""

from __future__ import annotations

import pytest
from rigpa_gnosis.services.live_embedding import LiveEmbeddingService
from rigpa_gnosis.services.local_embedding import (
    COLBERT_TOKEN_DIM,
    DENSE_EMBEDDING_DIM,
)


class _FakeVec:
    """Stand-in for a numpy array — only ``.tolist()`` is used."""

    def __init__(self, data: list[float]) -> None:
        self._data = data

    def tolist(self) -> list[float]:
        return list(self._data)


class _RecordingDense:
    """Fake fastembed ``TextEmbedding`` that records call arguments.

    ``embed`` returns a *generator* (as real fastembed does) so the test
    also proves the service consumes it into a concrete list.
    """

    def __init__(self) -> None:
        self.calls: list[object] = []

    def embed(self, documents: object, **_kwargs: object):  # type: ignore[no-untyped-def]
        self.calls.append(documents)
        assert isinstance(documents, list), (
            f"fastembed must receive a list, got {type(documents).__name__}"
        )
        return (_FakeVec([0.1] * DENSE_EMBEDDING_DIM) for _ in documents)


class _FakeTensor:
    def __init__(self, rows: list[list[float]]) -> None:
        self._rows = rows

    def detach(self) -> _FakeTensor:
        return self

    def cpu(self) -> _FakeTensor:
        return self

    def tolist(self) -> list[list[float]]:
        return [list(r) for r in self._rows]


class _RecordingColbert:
    def __init__(self) -> None:
        self.calls: list[object] = []

    def docFromText(self, docs: object, **_kwargs: object):  # type: ignore[no-untyped-def]
        self.calls.append(docs)
        assert isinstance(docs, list), (
            f"colbert must receive a list, got {type(docs).__name__}"
        )
        return [_FakeTensor([[0.2] * COLBERT_TOKEN_DIM, [0.3] * COLBERT_TOKEN_DIM]) for _ in docs]


def _service_with_fake_dense() -> tuple[LiveEmbeddingService, _RecordingDense]:
    svc = LiveEmbeddingService()
    fake = _RecordingDense()
    # Pre-seed the lazy slot so ``_load_dense_model`` short-circuits and
    # never imports fastembed.
    svc._dense_model = fake
    return svc, fake


def _service_with_fake_colbert() -> tuple[LiveEmbeddingService, _RecordingColbert]:
    svc = LiveEmbeddingService()
    fake = _RecordingColbert()
    svc._colbert_model = fake
    return svc, fake


@pytest.mark.asyncio
async def test_embed_forwards_flat_list_not_nested() -> None:
    """The exact bug: knowsys passes ``[note.body]``; fastembed must get it flat."""
    svc, fake = _service_with_fake_dense()

    result = await svc.embed(["note body text"], workload_hint="indexing")

    # Recorded argument is the flat list[str] — NOT a bare str, NOT nested.
    assert fake.calls == [["note body text"]]
    assert fake.calls[0] != "note body text"  # not unwrapped to bare str
    assert fake.calls[0] != [["note body text"]]  # not double-wrapped
    # Generator consumed into a concrete list of 768-dim vectors.
    assert isinstance(result, list)
    assert len(result) == 1
    assert len(result[0]) == DENSE_EMBEDDING_DIM


@pytest.mark.asyncio
async def test_embed_batch_preserves_order_and_shape() -> None:
    svc, fake = _service_with_fake_dense()

    result = await svc.embed(["alpha", "beta", "gamma"])

    assert fake.calls == [["alpha", "beta", "gamma"]]
    assert len(result) == 3
    assert all(len(v) == DENSE_EMBEDDING_DIM for v in result)


@pytest.mark.asyncio
async def test_embed_coerces_bare_str_defensively() -> None:
    """A bare str (Protocol violation) must not be iterated char-by-char."""
    svc, fake = _service_with_fake_dense()

    result = await svc.embed("hello")  # type: ignore[arg-type]

    assert fake.calls == [["hello"]]
    assert len(result) == 1
    assert len(result[0]) == DENSE_EMBEDDING_DIM


@pytest.mark.asyncio
async def test_embed_empty_input_yields_zero_vector_without_calling_model() -> None:
    svc, fake = _service_with_fake_dense()

    result = await svc.embed(["", "   ", "real text"])

    # Only the non-empty entry reaches fastembed.
    assert fake.calls == [["real text"]]
    assert len(result) == 3
    assert result[0] == [0.0] * DENSE_EMBEDDING_DIM
    assert result[1] == [0.0] * DENSE_EMBEDDING_DIM
    assert len(result[2]) == DENSE_EMBEDDING_DIM


@pytest.mark.asyncio
async def test_embed_all_empty_skips_model_entirely() -> None:
    svc, fake = _service_with_fake_dense()

    result = await svc.embed(["", "  "])

    assert fake.calls == []  # model never invoked
    assert result == [[0.0] * DENSE_EMBEDDING_DIM, [0.0] * DENSE_EMBEDDING_DIM]


@pytest.mark.asyncio
async def test_embed_tokens_forwards_list_and_batches() -> None:
    svc, fake = _service_with_fake_colbert()

    result = await svc.embed_tokens(["doc one", "doc two"])

    assert fake.calls == [["doc one", "doc two"]]
    assert len(result) == 2
    for rows in result:
        assert all(len(row) == COLBERT_TOKEN_DIM for row in rows)


@pytest.mark.asyncio
async def test_embed_tokens_empty_slot_is_empty_list() -> None:
    svc, fake = _service_with_fake_colbert()

    result = await svc.embed_tokens(["", "doc"])

    # Only the non-empty entry reaches colbert.
    assert fake.calls == [["doc"]]
    assert result[0] == []
    assert all(len(row) == COLBERT_TOKEN_DIM for row in result[1])
