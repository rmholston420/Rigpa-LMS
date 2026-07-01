"""Deterministic mock EEG adapter (ADR-020).

Used by the test suite and by ``RIGPA_EEG_SOURCE=mock`` runs. Generates
no hardware traffic and produces no data; the Phase 3 BioLink plugin is
responsible for synthesising sample frames when a fake data stream is
required.
"""

from __future__ import annotations


class MockHardware:
    """In-memory mock satisfying :class:`EEGHardwareProtocol` (ADR-020).

    ``start`` / ``stop`` flip an internal flag and are idempotent.
    ``is_healthy`` returns ``True`` while ``start`` has been called and
    ``stop`` has not.
    """

    name: str = "mock"
    sample_rate_hz: int = 256

    def __init__(self, *, sample_rate_hz: int = 256) -> None:
        self.sample_rate_hz = sample_rate_hz
        self._running: bool = False

    async def start(self) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    async def is_healthy(self) -> bool:
        return self._running


__all__ = ["MockHardware"]
