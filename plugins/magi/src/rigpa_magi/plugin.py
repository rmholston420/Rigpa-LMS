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

from rigpa_magi.orchestrator import ChatMessage, ModelCouncil
from rigpa_magi.schemas import MagiCouncillor
from rigpa_magi.settings import MagiSettings

if TYPE_CHECKING:
    from fastapi import FastAPI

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
        self._register_event_schemas()
        self._mount_router(app)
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
        """Mount the Slice 5.5 SSE council router on ``app``."""
        from rigpa_magi.router import build_router

        app.include_router(build_router(self._make_council))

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
        """Release resources acquired in :py:meth:`startup`."""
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
