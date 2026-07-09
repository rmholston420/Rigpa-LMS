"""MagiPlugin — Protocol-conformant Magi council plugin.

Satisfies the runtime-checkable ``RigpaPlugin`` Protocol from
``rigpa.core.plugins`` (ADR-001, ADR-009).

Slice 5.2 fleshes out ``startup`` into the councillor roster seed loader:
it parses ``seeds/default_councillors.yaml`` into validated
:class:`~rigpa_magi.schemas.MagiCouncillor` value objects and holds the
roster in memory on the instance (NO DB — persistence is Slice 5.9).
Resolution strategies, the orchestrator and event registration land in
Slice 5.4+.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog
import yaml

from rigpa_magi.evidence import EvidenceCache
from rigpa_magi.orchestrator import ChatMessage, ModelCouncil
from rigpa_magi.policy import ConstitutionPolicy, PolicyCache
from rigpa_magi.schemas import MagiCouncillor
from rigpa_magi.settings import MagiSettings
from rigpa_magi.subscribers import (
    MEDITATION_STATE_CHANGED_TOPIC,
    subscribe_constitution,
    subscribe_gnosis_evidence,
    subscribe_meditation_state_changed,
    unsubscribe_constitution,
    unsubscribe_gnosis_evidence,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from fastapi import FastAPI
    from rigpa.protocols.meditation import MeditationState

    from rigpa_magi.schemas import CouncilRequest

    _GnosisHandlers = tuple[
        Callable[[str, Any], Awaitable[None]], Callable[[str, Any], Awaitable[None]]
    ]

log = structlog.get_logger(__name__)


class MagiPlugin:
    """``RigpaPlugin`` Protocol implementation for the Magi plugin.

    Attributes are declared as class-level defaults so ``isinstance(instance,
    RigpaPlugin)`` succeeds without requiring subclass-side ``__init__``
    boilerplate. ``startup`` seeds the in-memory councillor roster from
    ``seeds/default_councillors.yaml``.
    """

    # --- required by RigpaPlugin (ADR-001, ADR-009) -----------------------
    name: str = "magi"
    version: str = "0.1.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ()
    kernel_compat: str = ">=0.5,<1.0"

    # --- optional HasMigrations (ADR-022) ---------------------------------
    migrations_path: Path = Path(__file__).resolve().parents[2] / "migrations"

    #: Default seed roster shipped with the plugin.
    seeds_path: Path = Path(__file__).resolve().parents[2] / "seeds" / "default_councillors.yaml"

    def __init__(self: MagiPlugin) -> None:
        self._started: bool = False
        self._roster: list[MagiCouncillor] = []
        self._settings: MagiSettings = MagiSettings()
        #: Latest meditation state observed off the bus (Slice 5.6). Held on
        #: the plugin — not the per-request orchestrator — so it survives
        #: across councils built by :meth:`_make_council`.
        self._meditation_state: MeditationState | None = None
        #: Handler ref returned by the subscriber, kept for symmetric
        #: unsubscribe in :meth:`shutdown`.
        self._meditation_handler: Callable[[str, Any], Awaitable[None]] | None = None
        #: In-process cache of recent Gnosis research reports (Slice 5.7).
        #: Held on the plugin — not the per-request council — so it survives
        #: across councils built by :meth:`_make_council`.
        self._evidence_cache: EvidenceCache = EvidenceCache()
        #: Handler refs returned by the Gnosis subscriber (started,
        #: stage_complete), kept for symmetric unsubscribe in :meth:`shutdown`.
        self._gnosis_handlers: _GnosisHandlers | None = None
        #: In-memory constitution policy cache (Slice 5.8). Held on the plugin
        #: — NO DB / NO ``magi_policy_cache`` table / NO Alembic migration this
        #: slice (persistence is deferred to Slice 5.9).
        self._policy_cache: PolicyCache = PolicyCache()
        #: Concrete :class:`PolicyDecision` reading the cached snapshot; its
        #: ``evaluate`` is passed to the router as the opt-in policy seam.
        self._policy: ConstitutionPolicy = ConstitutionPolicy(self._policy_cache)
        #: Handler ref returned by the constitution subscriber, kept for
        #: symmetric unsubscribe in :meth:`shutdown`.
        self._constitution_handler: Callable[[str, Any], Awaitable[None]] | None = None
        #: Optional async session factory (Slice 5.9). When set *before*
        #: ``startup``, the council path persists conversations via the opt-in
        #: seam. Left ``None`` by default so existing behaviour/tests are
        #: byte-for-byte unchanged — no DB writes.
        self._session_factory: Any | None = None

    # ------------------------------------------------------------------
    # Roster accessors
    # ------------------------------------------------------------------

    @property
    def councillors(self: MagiPlugin) -> list[MagiCouncillor]:
        """The active roster — councillors seeded with ``enabled=True``."""
        return [c for c in self._roster if c.enabled]

    @property
    def roster(self: MagiPlugin) -> list[MagiCouncillor]:
        """The full parsed roster, including ``enabled=False`` councillors."""
        return list(self._roster)

    # ------------------------------------------------------------------
    # Meditation state (Slice 5.6)
    # ------------------------------------------------------------------

    @property
    def meditation_state(self: MagiPlugin) -> MeditationState | None:
        """The latest :class:`MeditationState` observed off the bus, if any."""
        return self._meditation_state

    def _set_meditation_state(self: MagiPlugin, state: MeditationState) -> None:
        """Store the latest meditation state for future council context."""
        self._meditation_state = state

    # ------------------------------------------------------------------
    # Gnosis evidence attachment (Slice 5.7)
    # ------------------------------------------------------------------

    async def _attach_evidence(self: MagiPlugin, request: CouncilRequest) -> CouncilRequest:
        """Populate ``context_attachments`` from the cache before fan-out.

        Only fills in evidence when the caller supplied none — a request that
        already carries attachments is returned untouched (no-clobber). The
        matched attachments are then carried through the existing orchestrator
        path (``_build_user_turn`` / ``evidence_refs``) unchanged (decision D4).
        """
        if request.context_attachments:
            return request
        attachments = await self._evidence_cache.find_relevant(request.user_message)
        if not attachments:
            return request
        return request.model_copy(update={"context_attachments": attachments})

    # ------------------------------------------------------------------
    # Seed loader
    # ------------------------------------------------------------------

    @staticmethod
    def _load_seed_file(path: Path) -> list[dict[str, Any]]:
        """Parse ``path`` and return the raw ``councillors`` entry list."""
        with path.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        councillors = data.get("councillors", [])
        if not isinstance(councillors, list):
            raise ValueError(
                f"{path}: 'councillors' must be a list, got {type(councillors).__name__}"
            )
        return councillors

    @staticmethod
    def _build_roster(entries: list[dict[str, Any]], max_councillors: int) -> list[MagiCouncillor]:
        """Validate raw ``entries`` into a roster of :class:`MagiCouncillor`.

        Enforces weight bounds (via the model), id uniqueness, and the
        ``max_councillors`` cap on the *active* subset.
        """
        roster: list[MagiCouncillor] = []
        seen: set[str] = set()
        for entry in entries:
            councillor = MagiCouncillor(**entry)
            if councillor.id in seen:
                raise ValueError(f"duplicate councillor id: {councillor.id!r}")
            seen.add(councillor.id)
            roster.append(councillor)

        active = [c for c in roster if c.enabled]
        if len(active) > max_councillors:
            raise ValueError(
                f"active councillors ({len(active)}) exceed max_councillors ({max_councillors})"
            )
        return roster

    def _seed_roster(self: MagiPlugin, settings: MagiSettings) -> list[MagiCouncillor]:
        """Resolve the roster: settings override the YAML seed when present."""
        configured = getattr(settings, "councillors", None)
        entries = configured if configured else self._load_seed_file(self.seeds_path)
        return self._build_roster(entries, settings.max_councillors)

    # ------------------------------------------------------------------
    # Required lifecycle
    # ------------------------------------------------------------------

    async def startup(self: MagiPlugin, app: FastAPI) -> None:
        """Seed the roster, register event schemas, and mount the SSE router.

        Parses ``seeds/default_councillors.yaml`` (unless councillors are
        supplied via settings) into validated councillors held on the
        instance (no DB — persistence is Slice 5.9). Registers the four
        Magi ``v1`` event schemas with the shared registry (best-effort —
        the legacy in-process bus has none) and mounts the Slice 5.5
        ``POST /magi/council`` SSE router on ``app``.
        """
        settings = MagiSettings()
        self._settings = settings
        self._roster = self._seed_roster(settings)

        try:
            from rigpa.core.database import AsyncSessionLocal
            self._session_factory = AsyncSessionLocal
        except Exception as exc:
            log.warning("magi_session_factory_unavailable", reason=str(exc))
            self._session_factory = None
        # Slice 5.8: cold-load the constitution version into the in-memory
        # policy cache before mounting the router so the first request already
        # evaluates against a real snapshot (degrades to version 0 if the file
        # is missing — never crashes startup).
        await self._policy_cache.load()
        self._register_event_schemas()
        self._mount_router(app)
        # Slice 5.6: subscribe to meditation.state.changed so the council can
        # read the latest MeditationState from the plugin instance. Store the
        # handler ref so shutdown can unsubscribe the exact same closure.
        self._meditation_handler = subscribe_meditation_state_changed(self._set_meditation_state)
        # Slice 5.7: subscribe to the Gnosis research topics so recent reports
        # are cached and can be attached to incoming council requests. Store
        # the handler refs so shutdown can unsubscribe the exact closures.
        self._gnosis_handlers = subscribe_gnosis_evidence(self._evidence_cache)
        # Slice 5.8: subscribe to constitution.amended so the policy cache
        # atomically reloads when the constitution version changes. Store the
        # handler ref so shutdown can unsubscribe the exact same closure.
        self._constitution_handler = subscribe_constitution(self._policy_cache)
        self._started = True
        log.info(
            "plugin_startup",
            plugin=self.name,
            version=self.version,
            active_councillors=len(self.councillors),
            seeded_councillors=len(self._roster),
        )

    @staticmethod
    def _register_event_schemas() -> None:
        """Register the Magi ``v1`` event schemas with the shared registry.

        Best-effort, mirroring ``GnosisPlugin.startup``: the legacy
        in-process :class:`~rigpa.core.events.EventBus` has no ``registry``
        attribute (that lives on the durable ``KernelEventBus``), so
        registration is a no-op until Phase 1 wires the durable bus.
        """
        try:
            from rigpa.core.events import get_event_bus
            from rigpa.protocols.events import register_magi

            registry = get_event_bus().registry  # type: ignore[attr-defined]
            register_magi(registry)
        except (AttributeError, ImportError) as exc:
            log.debug("magi_schema_registry_deferred", reason=str(exc), slice="5.5")

    def _mount_router(self: MagiPlugin, app: FastAPI) -> None:
        """Mount the SSE council router and the Slice 5.9 threads router.

        The council router carries the 5.7 evidence and 5.8 policy seams plus
        the new opt-in 5.9 persistence seam (``None`` unless a session factory
        was configured — default behaviour is unchanged). The threads router is
        purely additive (cursor-paginated history at ``/api/v1/magi``).
        """
        from rigpa_magi.router import build_router, build_threads_router

        app.include_router(
            build_router(
                self._make_council,
                self._attach_evidence,
                self._policy.evaluate,
                self._build_persister(),
            )
        )
        app.include_router(build_threads_router())

    def _build_persister(self: MagiPlugin) -> Any | None:
        """Return the opt-in council persistence seam, or ``None``.

        Only wired when ``_session_factory`` was configured before startup;
        otherwise the council path performs no DB writes (default).
        """
        if self._session_factory is None:
            return None
        from rigpa_magi.persistence import build_council_persister

        model_by_councillor = {c.id: c.model for c in self._roster}
        return build_council_persister(self._session_factory, model_by_councillor)

    def _make_council(self: MagiPlugin) -> ModelCouncil:
        """Build a fresh :class:`ModelCouncil` wired to the kernel seams.

        A new orchestrator per request keeps the ``council_id`` state that
        :meth:`~rigpa_magi.orchestrator.ModelCouncil.fan_out` threads into
        ``resolve`` race-free across concurrent councils.
        """
        return ModelCouncil(
            roster=self._roster,
            llm=self._kernel_llm,
            publish=self._kernel_publish,
            settings=self._settings,
        )

    @staticmethod
    async def _kernel_llm(messages: list[ChatMessage], model: str) -> str:
        """Adapt the injected LLM seam to the kernel LiteLLM gateway.

        Converts the orchestrator's kernel-free :class:`ChatMessage` list to
        ``rigpa.core.llm.LLMMessage`` and calls the process gateway at the
        ``interactive`` workload hint. ``model`` (the councillor's configured
        model) is carried for future explicit routing; the ADR-016 gateway
        currently routes by workload hint, so it is not yet passed through.
        """
        from rigpa.core.llm import LLMMessage, get_gateway

        del model
        gateway = get_gateway()
        response = await gateway.chat(
            [LLMMessage(role=m.role, content=m.content) for m in messages],
            workload_hint="interactive",
        )
        return response.content

    @staticmethod
    async def _kernel_publish(topic: str, payload: dict[str, Any]) -> None:
        """Adapt the injected publisher port to the kernel event bus."""
        from rigpa.core.events import get_event_bus

        await get_event_bus().publish(topic, payload)

    async def shutdown(self: MagiPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`.

        Unsubscribes the Slice-5.6 meditation handler and the Slice-5.7 Gnosis
        handlers (idempotent — double-shutdown safe) so a restart does not
        double-wire the bus.
        """
        if self._meditation_handler is not None:
            try:
                from rigpa.core.events import get_event_bus

                get_event_bus().unsubscribe(
                    MEDITATION_STATE_CHANGED_TOPIC, self._meditation_handler
                )
            except Exception as exc:  # noqa: BLE001 — shutdown must not raise
                log.debug("magi_unsubscribe_meditation_failed", error=str(exc))
            finally:
                self._meditation_handler = None
        if self._gnosis_handlers is not None:
            try:
                unsubscribe_gnosis_evidence(self._gnosis_handlers)
            except Exception as exc:  # noqa: BLE001 — shutdown must not raise
                log.debug("magi_unsubscribe_gnosis_failed", error=str(exc))
            finally:
                self._gnosis_handlers = None
        if self._constitution_handler is not None:
            try:
                unsubscribe_constitution(self._constitution_handler)
            except Exception as exc:  # noqa: BLE001 — shutdown must not raise
                log.debug("magi_unsubscribe_constitution_failed", error=str(exc))
            finally:
                self._constitution_handler = None
        self._started = False
        self._roster = []
        log.info("plugin_shutdown", plugin=self.name)

    async def health_check(self: MagiPlugin) -> dict[str, Any]:
        """Return the plugin health payload under the 500 ms budget.

        Reports the in-memory roster size. Reads no I/O (the roster is
        seeded once at startup), so it stays well under the 500 ms
        Slice-2.1 contract budget.
        """
        return {
            "status": "ok" if self._started else "degraded",
            "name": self.name,
            "version": self.version,
            "councillors": len(self.councillors),
        }
