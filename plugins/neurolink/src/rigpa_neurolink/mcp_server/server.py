"""Neurolink MCP server — migrated from tektos/eeg_mcp_server.py.

Exposes EEG streaming over the Model Context Protocol.
All real hardware calls are guarded by the MockAdapter contract so
tests never touch physical devices.
"""
from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Adapter contract
# ---------------------------------------------------------------------------


@dataclass
class EEGSample:
    timestamp_us: int
    channel_data: list[float]
    sample_rate_hz: float
    metadata: dict[str, Any] = field(default_factory=dict)


class EEGAdapter(ABC):
    """Hardware abstraction layer.  Tests inject MockAdapter."""

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def stream(self) -> AsyncIterator[EEGSample]: ...

    @abstractmethod
    async def calibrate(self) -> dict[str, Any]: ...


class MockAdapter(EEGAdapter):
    """In-memory mock adapter used in tests."""

    def __init__(self, sample_count: int = 10, sample_rate_hz: float = 256.0) -> None:
        self._sample_count = sample_count
        self._sample_rate_hz = sample_rate_hz
        self._connected = False

    async def connect(self) -> None:
        self._connected = True
        logger.debug("MockAdapter connected")

    async def disconnect(self) -> None:
        self._connected = False
        logger.debug("MockAdapter disconnected")

    async def stream(self) -> AsyncIterator[EEGSample]:
        import time
        for i in range(self._sample_count):
            yield EEGSample(
                timestamp_us=int(time.time() * 1_000_000) + i,
                channel_data=[float(i % 8)] * 8,
                sample_rate_hz=self._sample_rate_hz,
            )
            await asyncio.sleep(0)

    async def calibrate(self) -> dict[str, Any]:
        return {"baseline_uv": 12.4, "impedance_ok": True, "channels": 8}


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------


class NeurolinkMCPServer:
    """Wraps an EEGAdapter and exposes data to Rigpa's MCP infrastructure."""

    def __init__(self, adapter: EEGAdapter | None = None) -> None:
        self._adapter = adapter or MockAdapter()
        self._running = False
        self._buffer: list[EEGSample] = []
        self._max_buffer = 1000

    async def start(self) -> None:
        await self._adapter.connect()
        self._running = True
        asyncio.create_task(self._collect())
        logger.info("NeurolinkMCPServer started")

    async def stop(self) -> None:
        self._running = False
        await self._adapter.disconnect()
        logger.info("NeurolinkMCPServer stopped")

    async def _collect(self) -> None:
        try:
            async for sample in self._adapter.stream():
                if not self._running:
                    break
                self._buffer.append(sample)
                if len(self._buffer) > self._max_buffer:
                    self._buffer.pop(0)
        except Exception:
            logger.exception("EEG collection error")

    async def get_latest(self, n: int = 10) -> list[EEGSample]:
        return self._buffer[-n:]

    async def calibrate(self) -> dict[str, Any]:
        return await self._adapter.calibrate()
