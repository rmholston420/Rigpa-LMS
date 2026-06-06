"""Adapter factory — §5.4.

Instantiates the correct :class:`~rigpa_neurolink.hardware.base.HardwareAdapter`
based on settings.  All hardware-specific imports are **inside** the
``if`` branches (lazy import) so that ``muselsl`` / ``openmuse`` are
never imported when running in mock mode — critical for test isolation.
"""
from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger(__name__)


def create_adapter(
    adapter_type: str = "mock",
    device_model: str = "muse_s_gen1",
    address: Optional[str] = None,
):
    """Factory function that instantiates the correct hardware adapter.

    Parameters
    ----------
    adapter_type:
        One of ``"mock"``, ``"ble"``, or ``"lsl"``.
    device_model:
        One of ``"muse_s_gen1"`` or ``"muse_s_athena"``.
        Ignored when *adapter_type* is ``"mock"``.
    address:
        Optional BLE MAC address.  Passed through to the adapter
        constructor or ``connect()`` call.

    Returns
    -------
    HardwareAdapter
        A concrete adapter instance (**not** yet connected).

    Raises
    ------
    ValueError
        If *adapter_type* or *device_model* is not recognised.
    """
    adapter_type = adapter_type.lower().strip()
    device_model = device_model.lower().strip()

    # ------------------------------------------------------------------
    # Mock — no hardware imports, safe for all test environments
    # ------------------------------------------------------------------
    if adapter_type == "mock":
        from rigpa_neurolink.hardware.mock import MockAdapter
        from rigpa_neurolink.hardware.base import DeviceModel

        dm = DeviceModel.MUSE_S_ATHENA if device_model == "muse_s_athena" else DeviceModel.MUSE_S_GEN1
        log.info("Creating MockAdapter (device_model=%s)", dm.value)
        return MockAdapter(device_model=dm)

    # ------------------------------------------------------------------
    # Muse S Gen 1 — BLE (muselsl subprocess)
    # ------------------------------------------------------------------
    if adapter_type == "ble" and device_model == "muse_s_gen1":
        from rigpa_neurolink.hardware.muse_s.ble_adapter import MuseSBleAdapter  # noqa: PLC0415

        log.info("Creating MuseSBleAdapter (address=%s)", address)
        return MuseSBleAdapter(address=address)

    # ------------------------------------------------------------------
    # Muse S Gen 1 — LSL consumer (muselsl already streaming)
    # ------------------------------------------------------------------
    if adapter_type == "lsl" and device_model == "muse_s_gen1":
        from rigpa_neurolink.hardware.muse_s.lsl_adapter import MuseSLslAdapter  # noqa: PLC0415

        log.info("Creating MuseSLslAdapter.")
        return MuseSLslAdapter()

    # ------------------------------------------------------------------
    # Muse S Athena — BLE (OpenMuse subprocess)
    # ------------------------------------------------------------------
    if adapter_type == "ble" and device_model == "muse_s_athena":
        from rigpa_neurolink.hardware.muse_athena.ble_adapter import AthenaBlueAdapter  # noqa: PLC0415

        log.info("Creating AthenaBlueAdapter (address=%s)", address)
        return AthenaBlueAdapter(address=address)

    raise ValueError(
        f"Unknown adapter configuration: adapter_type={adapter_type!r}, "
        f"device_model={device_model!r}.  "
        "Valid combinations: mock/*, ble/muse_s_gen1, lsl/muse_s_gen1, ble/muse_s_athena."
    )
