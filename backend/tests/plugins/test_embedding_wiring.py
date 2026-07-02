"""Slice 4.6 — kernel embedding-provider binding (kernel-side branches).

Covers the branches of
:func:`rigpa.plugins.embedding_wiring.bind_embedding_provider` that do
NOT import the knowsys search router:

* a missing provider is a graceful no-op (no exception);
* a provider advertising the tag but missing the accessor is a no-op;
* a broken provider (returns a non-Protocol object) fails loudly at boot;
* :meth:`PluginRegistry.find_by_capability` resolves the provider generically.

The *successful* bind path imports ``rigpa_knowsys.routers.search`` (which
attaches the knowsys ``notes`` TSVECTOR/Vector table to the shared
``Base.metadata``). Exercising it here would pollute the shared metadata
and break unrelated backend domain tests that ``create_all`` on SQLite,
so the happy path is asserted in the knowsys suite
(``plugins/knowsys/tests/test_embedding_wiring_integration.py``), which
runs as a separate pytest process.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from rigpa.plugins.embedding_wiring import bind_embedding_provider
from rigpa.plugins.registry import PluginRegistry


class _NoAccessorPlugin:
    name = "faux_provider"
    version = "0.0.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ("embedding",)
    kernel_compat = ">=0.5,<1.0"

    async def startup(self, app: FastAPI) -> None:  # pragma: no cover - unused
        return None

    async def shutdown(self) -> None:  # pragma: no cover - unused
        return None

    async def health_check(self) -> dict[str, object]:  # pragma: no cover - unused
        return {"status": "ok"}


class _BrokenProviderPlugin(_NoAccessorPlugin):
    name = "broken_provider"

    def get_embedding_service(self) -> object:
        return object()  # does NOT satisfy the EmbeddingService Protocol


def test_bind_no_provider_is_graceful_noop() -> None:
    """No provider registered → no override, no exception."""
    app = FastAPI()
    registry = PluginRegistry()

    bind_embedding_provider(app, registry)

    assert not app.dependency_overrides
    assert not hasattr(app.state, "embedding_service")


def test_bind_provider_without_accessor_is_noop() -> None:
    """Capability advertised but no get_embedding_service() → graceful no-op."""
    app = FastAPI()
    registry = PluginRegistry()
    registry.register(_NoAccessorPlugin())

    bind_embedding_provider(app, registry)

    assert not app.dependency_overrides
    assert not hasattr(app.state, "embedding_service")


def test_bind_broken_provider_fails_loudly() -> None:
    """A provider returning a non-Protocol object must raise at boot."""
    app = FastAPI()
    registry = PluginRegistry()
    registry.register(_BrokenProviderPlugin())

    with pytest.raises(TypeError, match="EmbeddingService Protocol"):
        bind_embedding_provider(app, registry)

    assert not app.dependency_overrides


def test_registry_find_by_capability() -> None:
    """The generic capability lookup returns the advertising plugin."""
    registry = PluginRegistry()
    provider = _NoAccessorPlugin()
    registry.register(provider)

    assert registry.find_by_capability("embedding") is provider
    assert registry.find_by_capability("nonexistent") is None
