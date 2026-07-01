"""GnosisPlugin — embedding-service plugin.

Slice 4.1 shipped the Protocol-conformant scaffold. Slice 4.2 wires a
concrete :class:`~rigpa_gnosis.services.local_embedding.LocalEmbeddingService`
into :py:meth:`startup` and exposes it via :py:meth:`get_embedding_service`
so Knowsys (Slices 4.5–4.6) can consume it through the frozen
``EmbeddingService`` Protocol seam (PR #11, ADR-036).

Design notes (see ``docs/Rigpa-LMS-Integration-Plan.md``, Phase 4):

- ``requires=()`` — Knowsys reaches Gnosis's concrete service through
  the frozen ``EmbeddingService`` Protocol seam, not a plugin edge
  (which would cycle at boot).
- ``provides=("embedding",)`` — capability tag mirroring the Protocol
  surface. The kernel plugin registry uses this so consumers can look
  up an embedding provider generically.
- ``kernel_compat=">=0.5,<1.0"`` — matches Knowsys (Phase 2).
- Slice 4.2 keeps ``startup``/``shutdown`` I/O-free: the deterministic
  hash backend needs no model download. The 500 ms ``health_check``
  budget is preserved.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from rigpa_gnosis.services import get_embedding_service
from rigpa_gnosis.services.local_embedding import LocalEmbeddingService
from rigpa_gnosis.settings import GnosisSettings

if TYPE_CHECKING:
    from fastapi import FastAPI

    from rigpa.core.events.schema_registry import SchemaRegistry
    from rigpa_gnosis.services.live_embedding import LiveEmbeddingService

log = structlog.get_logger(__name__)


class GnosisPlugin:
    """``RigpaPlugin`` Protocol implementation for the Gnosis plugin.

    Attributes are declared as class-level defaults so ``isinstance(instance,
    RigpaPlugin)`` succeeds without requiring subclass-side ``__init__``
    boilerplate. Slice 4.2 attaches the concrete embedding service in
    :py:meth:`startup` and releases it in :py:meth:`shutdown`.
    """

    # --- required by RigpaPlugin (ADR-001, ADR-009) -----------------------
    name: str = "gnosis"
    version: str = "0.1.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ("embedding",)
    kernel_compat: str = ">=0.5,<1.0"

    # --- optional HasMigrations (ADR-022) ---------------------------------
    migrations_path: Path = Path(__file__).resolve().parents[2] / "migrations"

    def __init__(self: GnosisPlugin) -> None:
        self._started: bool = False
        self._embedding_service: "LocalEmbeddingService | LiveEmbeddingService | None" = None
        self._settings: GnosisSettings | None = None
        # Slice 4.3 stashes the SchemaRegistry we registered our gnosis
        # v1 event schemas against so ``shutdown`` can be symmetric if
        # the kernel ever adds an unregister API. Today the registry is
        # process-global and Add-only, so this is informational only.
        self._event_registry: "SchemaRegistry | None" = None

    # ------------------------------------------------------------------
    # Required lifecycle
    # ------------------------------------------------------------------

    async def startup(self: GnosisPlugin, app: FastAPI) -> None:
        """Initialise plugin resources.

        Slice 4.2 constructs a deterministic-hash
        :class:`LocalEmbeddingService` (no model download, no I/O) so
        the ``health_check`` budget stays well under 500 ms. Slice 4.2.1
        honours ``phase_4_live_model=True`` by returning a
        :class:`LiveEmbeddingService` from the selector; its heavy ML
        imports (``fastembed``, ``colbert-ai``) are lazy and only fire
        on first ``embed`` / ``embed_tokens`` call, so ``startup``
        remains cheap even when live is on.

        The concrete service is stashed on the instance so
        :py:meth:`get_embedding_service` can return it to consumers.
        ``app`` is accepted for Protocol conformance; no router is
        mounted in this slice (Slice 4.7 adds the HTTP surface).
        """
        del app  # Slice 4.7 will mount routers here.
        self._settings = GnosisSettings()
        self._embedding_service = get_embedding_service(
            live_model_enabled=self._settings.phase_4_live_model,
        )

        # --- Slice 4.3: register the gnosis event schemas with the shared
        # SchemaRegistry so the SCOPE stage's ``gnosis.research.stage_complete``
        # publish path passes ADR-042 validation. The registry itself is a
        # process singleton owned by the kernel; we resolve it lazily so
        # tests that do not spin up the full kernel can still call startup
        # (they just get a fresh registry per test).
        try:
            from rigpa.core.events import get_event_bus
            from rigpa.protocols.events import register_gnosis

            registry = get_event_bus().registry  # type: ignore[attr-defined]
            register_gnosis(registry)
            self._event_registry = registry
        except (AttributeError, ImportError) as exc:
            # The in-process ``EventBus`` in ``rigpa.core.events.bus`` has
            # no ``registry`` attribute (that lives on ``KernelEventBus``
            # which is the outbox+schema-registry two-layer bus). Slice
            # 4.3 uses the simpler in-process bus for publishing (see
            # ``services/events.py``); schema registration becomes a
            # no-op until Phase 1 wires the KernelEventBus as default.
            # Recorded as reconciliation D19.
            log.debug(
                "gnosis_schema_registry_deferred",
                reason=str(exc),
                slice="4.3",
            )
            self._event_registry = None

        # --- Slice 4.4: subscribe to knowsys.note.created so the Gnosis
        # memory vector store can be populated as Knowsys writes notes
        # (phase-04 §4.D acceptance criterion #3). The handler is a
        # logger-only stub until Slice 4.5 wires the Knowsys MCP
        # get_note + embed-and-upsert flow.
        from rigpa_gnosis.subscribers import subscribe_note_created

        subscribe_note_created()

        self._started = True
        log.info(
            "plugin_startup",
            plugin=self.name,
            version=self.version,
            live_model_enabled=self._settings.phase_4_live_model,
            event_registry_wired=self._event_registry is not None,
            subscribers=["knowsys.note.created"],
        )

    async def shutdown(self: GnosisPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`.

        Slice 4.2's hash backend has nothing to release. Slice 4.3
        clears the event-registry handle. Slice 4.4 also unsubscribes
        the ``knowsys.note.created`` handler so a plugin restart does
        not double-deliver events to it. Live model handles will drop
        here when weight-caching lands (Slice 4.5+).
        """
        try:
            from rigpa.core.events import get_event_bus
            from rigpa_gnosis.subscribers.knowsys import (
                NOTE_CREATED_TOPIC,
                handle_note_created,
            )

            get_event_bus().unsubscribe(NOTE_CREATED_TOPIC, handle_note_created)
        except Exception as exc:  # noqa: BLE001 — shutdown must not raise
            log.debug("gnosis_unsubscribe_note_created_failed", error=str(exc))

        self._embedding_service = None
        self._settings = None
        self._event_registry = None
        self._started = False
        log.info("plugin_shutdown", plugin=self.name)

    async def health_check(self: GnosisPlugin) -> dict[str, Any]:
        """Return the plugin health payload under the 500 ms budget.

        Slice 4.2 adds an ``embedding`` sub-dict with the current
        backend's identity so the platform-level ``/health`` aggregator
        can surface which flavour of embedder is live without touching
        the models themselves.
        """
        embedding: dict[str, Any] | None = (
            self._embedding_service.describe() if self._embedding_service else None
        )
        return {
            "status": "ok" if self._started else "degraded",
            "name": self.name,
            "version": self.version,
            "embedding": embedding,
        }

    # ------------------------------------------------------------------
    # Capability accessor — Slices 4.5–4.6 wire Knowsys to this.
    # ------------------------------------------------------------------

    def get_embedding_service(
        self: GnosisPlugin,
    ) -> "LocalEmbeddingService | LiveEmbeddingService":
        """Return the running embedding service.

        Returns either a :class:`LocalEmbeddingService` (deterministic
        hash backend, default) or a :class:`LiveEmbeddingService`
        (fastembed + ColBERT-v2, when ``phase_4_live_model=True`` at
        startup). Both structurally satisfy the frozen
        ``EmbeddingService`` Protocol.

        Raises:
            RuntimeError: if called before :py:meth:`startup` (or after
                :py:meth:`shutdown`). The kernel plugin loader guarantees
                ``startup`` runs before any consumer resolves the
                ``embedding`` capability, but tests exercising the
                accessor directly must call ``startup`` first.
        """
        if self._embedding_service is None:
            raise RuntimeError(
                "GnosisPlugin.get_embedding_service() called before startup() "
                "or after shutdown(). Consumers should resolve the 'embedding' "
                "capability via the kernel plugin registry."
            )
        return self._embedding_service
