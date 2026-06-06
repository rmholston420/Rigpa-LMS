"""NeuroLink plugin entry-point class — §5.8.

This class is the single object registered in the ``rigpa.plugins`` entry
point group and is the bridge between the Rigpa plugin infrastructure and
all neurolink subsystems.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import FastAPI

from rigpa.plugins.base import RigpaPlugin
from rigpa_neurolink.hub import EEGHub
from rigpa_neurolink.schemas import PluginHealthResponse

log = logging.getLogger(__name__)


class NeuroLinkPlugin(RigpaPlugin):
    """Rigpa plugin that provides EEG / neurolink capabilities.

    Lifecycle
    ---------
    1. ``setup(app)`` — called by the core loader at startup.
       Creates the :class:`~rigpa_neurolink.hub.EEGHub`,
       instantiates the hardware adapter via :func:`~rigpa_neurolink.adapter_factory.create_adapter`,
       starts the :class:`~rigpa_neurolink.eeg_pump.EEGPump`,
       and mounts the router.
    2. ``teardown()`` — called at application shutdown.
       Stops the pump and disconnects the adapter.
    """

    def __init__(self) -> None:
        self._hub: Optional[EEGHub] = None
        self._pump = None  # EEGPump — late import to avoid circular deps
        self._adapter = None  # HardwareAdapter

    # ------------------------------------------------------------------
    # RigpaPlugin identity
    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        return "neurolink"

    @property
    def version(self) -> str:
        from importlib.metadata import version

        try:
            return version("rigpa-neurolink")
        except Exception:  # noqa: BLE001
            return "0.0.0.dev"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def setup(self, app: FastAPI) -> None:  # type: ignore[override]
        """Initialise neurolink subsystems and mount the API router."""
        from rigpa.core.config import settings
        from rigpa_neurolink.adapter_factory import create_adapter
        from rigpa_neurolink.eeg_pump import EEGPump
        from rigpa_neurolink.router import configure as router_configure
        from rigpa_neurolink.router import router as neurolink_router

        self._hub = EEGHub()

        # Read adapter config from rigpa settings (fall back to mock mode).
        nl_settings = getattr(settings, "neurolink", None)
        adapter_type  = getattr(nl_settings, "adapter", "mock") if nl_settings else "mock"
        device_model  = getattr(nl_settings, "device_model", "muse_s_gen1") if nl_settings else "muse_s_gen1"
        ble_address   = getattr(nl_settings, "ble_address", None) if nl_settings else None

        self._adapter = create_adapter(
            adapter_type=adapter_type,
            device_model=device_model,
            address=ble_address,
        )

        self._pump = EEGPump(
            adapter=self._adapter,
            hub=self._hub,
            poll_hz=4.0,
        )

        # Inject hub + adapter into the router module.
        router_configure(self._hub, self._adapter)

        # Mount the plugin router onto the FastAPI app.
        app.include_router(neurolink_router)

        # Start the pump in a background task; connection failure is non-fatal.
        try:
            await self._pump.start()
            log.info("NeuroLinkPlugin started (adapter=%s).", adapter_type)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "NeuroLinkPlugin: EEGPump failed to start (%s). "
                "Running in degraded mode (no hardware).",
                exc,
            )

    async def teardown(self) -> None:  # type: ignore[override]
        """Stop the EEG pump and disconnect from hardware."""
        if self._pump is not None:
            try:
                await self._pump.stop()
            except Exception as exc:  # noqa: BLE001
                log.warning("EEGPump teardown error: %s", exc)
        log.info("NeuroLinkPlugin torn down.")

    # ------------------------------------------------------------------
    # Optional RigpaPlugin methods
    # ------------------------------------------------------------------

    def get_router(self):
        from rigpa_neurolink.router import router as neurolink_router

        return neurolink_router

    async def health_check(self) -> dict:
        connected = self._hub.is_connected() if self._hub else False
        adapter_name = (
            type(self._adapter).__name__ if self._adapter is not None else "none"
        )
        return PluginHealthResponse(
            status="ok" if connected else "degraded",
            hardware_connected=connected,
            adapter=adapter_name,
        ).model_dump()
