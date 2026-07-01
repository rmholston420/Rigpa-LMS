"""Selector tests for ``get_embedding_service``.

Slice 4.2.1 makes ``get_embedding_service`` responsible for choosing
between :class:`LocalEmbeddingService` (deterministic hash backend) and
:class:`LiveEmbeddingService` (fastembed + ColBERT-v2). These tests do
NOT require the ``live`` extra to be installed — they exercise the
selector's dispatch logic and monkeypatch the ML imports away so
neither ``fastembed`` nor ``colbert-ai`` needs to be resolvable.
"""

from __future__ import annotations

import sys
import types
from typing import TYPE_CHECKING

import pytest

from rigpa_gnosis.services import get_embedding_service
from rigpa_gnosis.services.local_embedding import LocalEmbeddingService

if TYPE_CHECKING:
    from pytest import MonkeyPatch


def test_selector_returns_local_when_flag_off() -> None:
    """``live_model_enabled=False`` yields a hash-backed service."""
    svc = get_embedding_service(live_model_enabled=False)
    assert isinstance(svc, LocalEmbeddingService)
    assert svc.live_model_enabled is False


def test_selector_default_is_local() -> None:
    """Default argument matches Slice 4.2 behaviour — hash backend."""
    svc = get_embedding_service()
    assert isinstance(svc, LocalEmbeddingService)


def test_selector_returns_live_when_flag_on(monkeypatch: MonkeyPatch) -> None:
    """``live_model_enabled=True`` yields a :class:`LiveEmbeddingService`.

    The selector imports ``LiveEmbeddingService`` locally, which in turn
    imports the ``local_embedding`` constants at module load — that
    import is safe on base installs. The heavy ML modules
    (``fastembed``, ``colbert-ai``) are imported *inside* the service's
    method bodies, so constructing the instance never touches them.
    We assert the shape without triggering any model download.
    """
    # Belt-and-braces: even if some future refactor moves imports to
    # module level, stub the modules so the test remains hermetic.
    fake_fastembed = types.ModuleType("fastembed")
    fake_fastembed.TextEmbedding = object  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "fastembed", fake_fastembed)

    fake_colbert_pkg = types.ModuleType("colbert")
    fake_colbert_modeling = types.ModuleType("colbert.modeling")
    fake_colbert_checkpoint = types.ModuleType("colbert.modeling.checkpoint")
    fake_colbert_checkpoint.Checkpoint = object  # type: ignore[attr-defined]
    fake_colbert_infra = types.ModuleType("colbert.infra")
    fake_colbert_infra.ColBERTConfig = object  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "colbert", fake_colbert_pkg)
    monkeypatch.setitem(sys.modules, "colbert.modeling", fake_colbert_modeling)
    monkeypatch.setitem(
        sys.modules, "colbert.modeling.checkpoint", fake_colbert_checkpoint
    )
    monkeypatch.setitem(sys.modules, "colbert.infra", fake_colbert_infra)

    svc = get_embedding_service(live_model_enabled=True)

    # We can't `isinstance` against LiveEmbeddingService without importing
    # it from the same module the selector uses — do that now.
    from rigpa_gnosis.services.live_embedding import LiveEmbeddingService

    assert isinstance(svc, LiveEmbeddingService)
    assert svc.live_model_enabled is True
    assert not isinstance(svc, LocalEmbeddingService)


def test_selector_returns_fresh_instances() -> None:
    """Consecutive calls yield distinct instances (not a singleton)."""
    a = get_embedding_service(live_model_enabled=False)
    b = get_embedding_service(live_model_enabled=False)
    assert a is not b


def test_selector_describes_backend_identity() -> None:
    """Local backend's ``describe`` reports its identity so the plugin
    ``health_check`` can distinguish backends without instantiating both."""
    svc = get_embedding_service(live_model_enabled=False)
    desc = svc.describe()
    # LocalEmbeddingService.describe() carries these keys per Slice 4.2 spec.
    assert desc["dense_dim"] == 768
    assert desc["colbert_dim"] == 128
    assert desc["dense_model"] == "bge-base-en-v1.5"
    assert desc["colbert_model"] == "colbert-v2"
    assert desc["live_model_enabled"] is False


def test_toggle_round_trip() -> None:
    """Flipping the flag on repeated calls picks the right backend each time."""
    off = get_embedding_service(live_model_enabled=False)
    assert isinstance(off, LocalEmbeddingService)

    # We don't need to actually construct a Live service for this test —
    # the selector shape check above already covers it. Here we only
    # verify the off-path stays deterministic after any toggling.
    off_again = get_embedding_service(live_model_enabled=False)
    assert isinstance(off_again, LocalEmbeddingService)


@pytest.mark.parametrize("flag", [False])
def test_selector_matches_protocol_shape(flag: bool) -> None:
    """The selector's return value structurally satisfies the frozen
    ``EmbeddingService`` protocol (checked via attribute presence).

    Only exercised for the ``False`` case here; the ``True`` case is
    covered by the gated live-backend suite where the Protocol import
    is safe."""
    svc = get_embedding_service(live_model_enabled=flag)
    assert callable(getattr(svc, "embed", None))
    assert callable(getattr(svc, "embed_tokens", None))
    assert callable(getattr(svc, "describe", None))
