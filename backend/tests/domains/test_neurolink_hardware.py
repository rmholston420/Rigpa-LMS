"""Tests for the Phase 3 neurolink hardware prep stub (Slice 1.L2, ADR-020)."""

from __future__ import annotations

from typing import cast

import pytest

from rigpa.domains.neurolink.hardware import (
    EEGHardwareProtocol,
    MockHardware,
    get_brainflow_client,
)
from rigpa.domains.neurolink.hardware import brainflow as bf_module

pytestmark = pytest.mark.phase1


class TestImportSurface:
    def test_package_imports(self) -> None:
        # If this import path is broken, the rest of the suite fails too.
        import rigpa.domains.neurolink  # noqa: F401
        import rigpa.domains.neurolink.hardware  # noqa: F401
        import rigpa.domains.neurolink.hardware.brainflow  # noqa: F401
        import rigpa.domains.neurolink.hardware.mock  # noqa: F401

    def test_public_exports(self) -> None:
        from rigpa.domains.neurolink import hardware

        for name in ("EEGHardwareProtocol", "MockHardware", "get_brainflow_client"):
            assert hasattr(hardware, name)


class TestBrainFlowStub:
    def test_is_brainflow_available_returns_bool(self) -> None:
        assert isinstance(bf_module.is_brainflow_available(), bool)

    def test_get_brainflow_client_raises_when_absent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(bf_module, "_BRAINFLOW_AVAILABLE", False)
        with pytest.raises(ImportError) as excinfo:
            get_brainflow_client()
        msg = str(excinfo.value)
        assert "brainflow" in msg
        assert "uv add" in msg
        assert "Phase 3" in msg


class TestMockHardware:
    @pytest.mark.asyncio
    async def test_lifecycle(self) -> None:
        hw = MockHardware()
        assert await hw.is_healthy() is False
        await hw.start()
        assert await hw.is_healthy() is True
        await hw.stop()
        assert await hw.is_healthy() is False

    @pytest.mark.asyncio
    async def test_start_is_idempotent(self) -> None:
        hw = MockHardware()
        await hw.start()
        await hw.start()
        assert await hw.is_healthy() is True

    @pytest.mark.asyncio
    async def test_stop_is_idempotent(self) -> None:
        hw = MockHardware()
        await hw.stop()
        assert await hw.is_healthy() is False

    def test_default_sample_rate_is_256(self) -> None:
        assert MockHardware().sample_rate_hz == 256

    def test_sample_rate_override(self) -> None:
        assert MockHardware(sample_rate_hz=512).sample_rate_hz == 512

    def test_name_is_mock(self) -> None:
        assert MockHardware().name == "mock"


class TestEEGHardwareProtocol:
    def test_mock_satisfies_protocol(self) -> None:
        hw = MockHardware()
        # runtime_checkable Protocol — structural isinstance check.
        assert isinstance(hw, EEGHardwareProtocol)

    def test_incomplete_class_fails_protocol(self) -> None:
        class Broken:
            name = "broken"
            sample_rate_hz = 256
            # Missing async lifecycle methods.

        instance = cast(object, Broken())
        assert not isinstance(instance, EEGHardwareProtocol)
