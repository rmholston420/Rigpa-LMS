"""Shared fixtures for the rigpa-neurolink plugin test suite (spec §15.3).

Two primary fixtures:
- ``mock_eeg_hub`` — EEGHub + EEGPump wired to MockAdapter(MUSE_S_GEN1)
- ``mock_athena_hub`` — EEGHub + EEGPump wired to MockAdapter(MUSE_S_ATHENA)

Neither fixture requires real hardware or an active BLE connection.
"""
from __future__ import annotations

import pytest
import pytest_asyncio

from rigpa_neurolink.hardware.base import DeviceModel
from rigpa_neurolink.hardware.mock import MockAdapter
from rigpa_neurolink.hub import EEGHub
from rigpa_neurolink.eeg_pump import EEGPump


@pytest_asyncio.fixture
async def mock_eeg_hub() -> tuple[EEGHub, EEGPump]:
    """Yield a (hub, pump) pair backed by MockAdapter for MUSE_S_GEN1.

    The pump is NOT started by this fixture — individual tests control lifecycle.
    """
    hub = EEGHub()
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    pump = EEGPump(adapter=adapter, hub=hub, poll_hz=4.0)
    yield hub, pump
    # Ensure pump is stopped even if the test crashes
    if pump.is_running():
        await pump.stop()


@pytest_asyncio.fixture
async def mock_athena_hub() -> tuple[EEGHub, EEGPump]:
    """Yield a (hub, pump) pair backed by MockAdapter for MUSE_S_ATHENA.

    The Athena mock produces synthetic fNIRS data in addition to EEG channels.
    """
    hub = EEGHub()
    adapter = MockAdapter(DeviceModel.MUSE_S_ATHENA)
    await adapter.connect()
    pump = EEGPump(adapter=adapter, hub=hub, poll_hz=4.0)
    yield hub, pump
    if pump.is_running():
        await pump.stop()
