"""Tests for MockAdapter — the hardware-free EEG simulator.

All tests use MockAdapter exclusively; no real Muse S hardware is required.
Spec §15.3 mandates: tests use MockAdapter only — never real hardware.
"""
from __future__ import annotations

import pytest

from rigpa_neurolink.hardware.base import DeviceModel
from rigpa_neurolink.hardware.mock import MockAdapter

# Expected EEG channel names for each device model
_GEN1_CHANNELS = {"TP9", "AF7", "AF8", "TP10"}
_ATHENA_EXTRA_CHANNELS = {"AUX1", "AUX2", "AUX3", "AUX4"}
_ATHENA_CHANNELS = _GEN1_CHANNELS | _ATHENA_EXTRA_CHANNELS


@pytest.mark.asyncio
async def test_mock_adapter_connects():
    """MockAdapter.connect() must set is_connected() to True."""
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    assert not adapter.is_connected()
    await adapter.connect()
    assert adapter.is_connected()


@pytest.mark.asyncio
async def test_mock_adapter_disconnects():
    """MockAdapter.disconnect() must set is_connected() to False."""
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    await adapter.disconnect()
    assert not adapter.is_connected()


@pytest.mark.asyncio
async def test_mock_adapter_produces_sample():
    """read_sample() must return an EEGSample with all Gen1 channel keys."""
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    sample = await adapter.read_sample()
    assert set(sample.channels.keys()) == _GEN1_CHANNELS


@pytest.mark.asyncio
async def test_mock_adapter_sample_values_are_numeric():
    """Channel values in an EEGSample must be finite floats."""
    import math

    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    sample = await adapter.read_sample()
    for ch, val in sample.channels.items():
        assert isinstance(val, float), f"Channel {ch} is not a float: {val!r}"
        assert math.isfinite(val), f"Channel {ch} has non-finite value: {val}"


@pytest.mark.asyncio
async def test_mock_adapter_sample_has_timestamp():
    """EEGSample must carry a positive UNIX timestamp."""
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    sample = await adapter.read_sample()
    assert sample.timestamp > 0


@pytest.mark.asyncio
async def test_mock_adapter_battery_pct():
    """EEGSample must include a battery_pct between 0 and 100."""
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    sample = await adapter.read_sample()
    assert 0 <= sample.battery_pct <= 100


@pytest.mark.asyncio
async def test_mock_gen1_no_fnirs():
    """Gen1 adapter must NOT produce fNIRS data."""
    adapter = MockAdapter(DeviceModel.MUSE_S_GEN1)
    await adapter.connect()
    sample = await adapter.read_sample()
    assert sample.fnirs is None


@pytest.mark.asyncio
async def test_mock_athena_includes_fnirs():
    """Athena adapter must produce fNIRS data with 'oxy' and 'deoxy' keys."""
    adapter = MockAdapter(DeviceModel.MUSE_S_ATHENA)
    await adapter.connect()
    sample = await adapter.read_sample()
    assert sample.fnirs is not None
    assert "oxy" in sample.fnirs
    assert "deoxy" in sample.fnirs


@pytest.mark.asyncio
async def test_mock_athena_has_extra_channels():
    """Athena must expose AUX1–AUX4 in addition to the standard 4 channels."""
    adapter = MockAdapter(DeviceModel.MUSE_S_ATHENA)
    await adapter.connect()
    sample = await adapter.read_sample()
    assert set(sample.channels.keys()) == _ATHENA_CHANNELS


@pytest.mark.asyncio
async def test_mock_device_model_stored():
    """device_model property must reflect the model passed to __init__."""
    adapter = MockAdapter(DeviceModel.MUSE_S_ATHENA)
    assert adapter.device_model == DeviceModel.MUSE_S_ATHENA
