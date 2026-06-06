"""Neurolink MCP server — migrated from v2 tektos/eeg_mcp_server.py.

Exposes EEG streaming capability to MCP-compatible clients.
All hardware access goes through MockAdapter in test environments.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class MockAdapter:
    """Mock EEG adapter — used in tests and CI. Never real hardware."""

    async def connect(self, device_id: str) -> bool:
        logger.debug("MockAdapter: connect(%s)", device_id)
        return True

    async def read_chunk(self, channel_count: int = 8) -> list[list[float]]:
        import random
        return [[random.gauss(0, 1) for _ in range(channel_count)] for _ in range(32)]

    async def disconnect(self) -> None:
        logger.debug("MockAdapter: disconnect")


class EegMcpServer:
    """Minimal MCP server for EEG data streaming.

    In production, replace MockAdapter with a real LSL/OpenBCI/Brainflow adapter.
    The adapter interface contract: connect(device_id), read_chunk(), disconnect().
    """

    def __init__(self, adapter: Optional[Any] = None) -> None:
        self._adapter = adapter or MockAdapter()
        self._running = False
        self._device_id: Optional[str] = None

    async def start(self, device_id: str) -> None:
        connected = await self._adapter.connect(device_id)
        if not connected:
            raise RuntimeError(f"Failed to connect to EEG device: {device_id}")
        self._device_id = device_id
        self._running = True
        logger.info("EegMcpServer started for device %s", device_id)

    async def stop(self) -> None:
        self._running = False
        await self._adapter.disconnect()
        logger.info("EegMcpServer stopped")

    async def stream(self, channel_count: int = 8) -> list[list[float]]:
        if not self._running:
            raise RuntimeError("Server is not running. Call start() first.")
        return await self._adapter.read_chunk(channel_count=channel_count)

    @property
    def is_running(self) -> bool:
        return self._running
