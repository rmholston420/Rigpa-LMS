"""Tests for EEGPump lifecycle and hub integration.

All tests use the ``mock_eeg_hub`` fixture from conftest.py — no real hardware.
"""
from __future__ import annotations

import asyncio

import pytest

from rigpa_neurolink.hardware.base import DeviceModel
from rigpa_neurolink.hardware.mock import MockAdapter
from rigpa_neurolink.hub import EEGHub
from rigpa_neurolink.eeg_pump import EEGPump


@pytest.mark.asyncio
async def test_eeg_pump_updates_hub(mock_eeg_hub):
    """Pump must update the hub with at least one sample after running.

    At 4 Hz the pump fires every 0.25 s.  Sleeping 0.5 s gives ~2 cycles.
    """
    hub, pump = mock_eeg_hub
    await pump.start()
    await asyncio.sleep(0.5)  # Allow 2 cycles at 4 Hz
    await pump.stop()

    assert hub.get_latest() is not None
    assert hub.is_connected()


@pytest.mark.asyncio
async def test_eeg_pump_is_running_after_start(mock_eeg_hub):
    """After start(), is_running() must return True."""
    hub, pump = mock_eeg_hub
    await pump.start()
    assert pump.is_running()
    await pump.stop()


@pytest.mark.asyncio
async def test_eeg_pump_is_not_running_after_stop(mock_eeg_hub):
    """After stop(), is_running() must return False."""
    hub, pump = mock_eeg_hub
    await pump.start()
    await pump.stop()
    assert not pump.is_running()


@pytest.mark.asyncio
async def test_eeg_pump_multiple_samples(mock_eeg_hub):
    """Hub should receive multiple samples after several pump cycles."""
    hub, pump = mock_eeg_hub
    await pump.start()
    await asyncio.sleep(0.75)  # ~3 cycles
    await pump.stop()

    latest = hub.get_latest()
    assert latest is not None
    assert len(latest.channels) == 4  # TP9, AF7, AF8, TP10


@pytest.mark.asyncio
async def test_eeg_pump_athena_hub(mock_athena_hub):
    """EEGPump works correctly with the Athena mock adapter."""
    hub, pump = mock_athena_hub
    await pump.start()
    await asyncio.sleep(0.5)
    await pump.stop()

    latest = hub.get_latest()
    assert latest is not None
    # Athena has 8 EEG channels
    assert len(latest.channels) == 8
    # Athena should also carry fNIRS data
    assert latest.fnirs is not None
    assert "oxy" in latest.fnirs


@pytest.mark.asyncio
async def test_eeg_pump_double_start_is_safe(mock_eeg_hub):
    """Calling start() twice must not raise or create duplicate tasks."""
    hub, pump = mock_eeg_hub
    await pump.start()
    await pump.start()  # second call must be idempotent
    await asyncio.sleep(0.25)
    await pump.stop()
    assert not pump.is_running()


@pytest.mark.asyncio
async def test_eeg_pump_stop_without_start_is_safe():
    """Calling stop() before start() must not raise."""
    hub = EEGHub()
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    pump = EEGPump(adapter=adapter, hub=hub, poll_hz=4.0)
    # Should not raise
    await pump.stop()
    assert not pump.is_running()
