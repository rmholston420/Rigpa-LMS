"""Kernel-side wiring that binds an embedding provider into knowsys search.

Slice 4.6. The knowsys ``/search`` router depends on an
:class:`~rigpa_knowsys.services.embedding_protocol.EmbeddingService` via
a FastAPI dependency (``get_embedding_service``) whose production body
raises 503 on purpose — it is a fail-loud self-guard until a provider is
bound. This module performs that binding once, at startup, after every
plugin's ``startup`` has run.

Provider resolution is generic (ADR-036): we look up whichever plugin
advertises the ``"embedding"`` capability in its ``provides`` tuple
rather than hard-coding ``"gnosis"``. The kernel then reads the live
service off that plugin and installs a FastAPI dependency override
keyed by the knowsys router symbol.

ADR-007 note: importing a plugin *router symbol* to use as the override
key is a kernel→plugin edge (not plugin→plugin), which is the idiomatic
way FastAPI ``dependency_overrides`` are keyed. That keeps the seam a
one-directional kernel dependency and preserves the ADR-036 rule that
knowsys never imports a concrete embedding model.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI

    from rigpa.plugins.registry import PluginRegistry

log = structlog.get_logger(__name__)

#: Capability tag advertised by the embedding provider plugin's ``provides``.
EMBEDDING_CAPABILITY = "embedding"


def bind_embedding_provider(app: FastAPI, registry: PluginRegistry) -> None:
    """Bind the registered embedding provider into knowsys ``/search``.

    Resolves the plugin advertising the :data:`EMBEDDING_CAPABILITY` tag,
    reads its live ``EmbeddingService`` via ``get_embedding_service()``,
    and installs a FastAPI dependency override so the knowsys search
    router returns 200 instead of its built-in 503. The service is also
    stashed on ``app.state.embedding_service`` for reuse (Slice 4.5).

    Graceful no-op: if no provider is registered the function logs a
    warning and returns without raising, so the endpoint keeps its 503
    self-guard and there is no regression when the provider is absent.

    Raises:
        TypeError: if the resolved provider yields an object that does
            not satisfy the ``EmbeddingService`` Protocol — a broken
            provider must fail loudly at boot, not per request.
    """
    provider = registry.find_by_capability(EMBEDDING_CAPABILITY)
    if provider is None:
        log.warning("embedding_provider_unbound", capability=EMBEDDING_CAPABILITY)
        return

    accessor = getattr(provider, "get_embedding_service", None)
    if not callable(accessor):
        log.warning(
            "embedding_provider_missing_accessor",
            capability=EMBEDDING_CAPABILITY,
            plugin=provider.name,
        )
        return

    service = accessor()

    # Runtime-checkable Protocol: assert the seam is honoured at boot.
    from rigpa_knowsys.services.embedding_protocol import EmbeddingService

    if not isinstance(service, EmbeddingService):
        raise TypeError(
            f"Plugin '{provider.name}' provides the '{EMBEDDING_CAPABILITY}' "
            "capability but its get_embedding_service() returned an object "
            "that does not satisfy the EmbeddingService Protocol."
        )

    # Kernel→plugin import of the router symbol used as the override key
    # (ADR-007/ADR-036 — see module docstring).
    from rigpa_knowsys.routers.search import (
        get_embedding_service as knowsys_get_embedding_service,
    )

    app.dependency_overrides[knowsys_get_embedding_service] = lambda svc=service: svc
    app.state.embedding_service = service

    log.info(
        "embedding_provider_bound",
        capability=EMBEDDING_CAPABILITY,
        plugin=provider.name,
        service=type(service).__name__,
    )


__all__ = ["EMBEDDING_CAPABILITY", "bind_embedding_provider"]
