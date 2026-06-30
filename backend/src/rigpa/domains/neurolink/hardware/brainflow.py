"""BrainFlow primary EEG hardware adapter — Phase 3 prep stub (ADR-020).

Phase 1 ships only the import surface and the
:class:`EEGHardwareProtocol` contract that Phase 3 adapters must satisfy.
:func:`get_brainflow_client` lazily attempts to import ``brainflow``; if
the package is not installed it raises :class:`ImportError` with the
exact command to install it.

This module never raises at import time even when ``brainflow`` is
absent — that would prevent the rest of the neurolink domain from being
importable in environments (CI, sandbox, headless dev) that have no
hardware library installed.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

try:
    import brainflow  # type: ignore[import-not-found,import-untyped,unused-ignore]  # noqa: F401

    _BRAINFLOW_AVAILABLE = True
except ImportError:
    _BRAINFLOW_AVAILABLE = False


@runtime_checkable
class EEGHardwareProtocol(Protocol):
    """Structural contract every Phase 3 EEG adapter must satisfy (ADR-020).

    The contract is intentionally minimal in Phase 1: just enough for the
    BioLink plugin to start / stop the device and read its current sample
    rate. Full DSP-side requirements land in Phase 3.
    """

    name: str
    """Human-readable adapter name, e.g. ``"brainflow"`` or ``"mock"``."""

    sample_rate_hz: int
    """Effective EEG sample rate in Hz."""

    async def start(self) -> None:
        """Begin streaming. Must be idempotent."""

    async def stop(self) -> None:
        """Stop streaming and release device resources. Idempotent."""

    async def is_healthy(self) -> bool:
        """Return ``True`` while the device link is alive."""


def is_brainflow_available() -> bool:
    """Return ``True`` if the ``brainflow`` package imported successfully."""
    return _BRAINFLOW_AVAILABLE


def get_brainflow_client() -> object:
    """Return the BrainFlow ``BoardShim`` class (deferred import).

    Raises
    ------
    ImportError
        If ``brainflow`` is not installed. The error message includes the
        exact ``uv add`` command operators should run, and notes that this
        is a Phase 3 dependency not required for Phase 1 or Phase 2 work.
    """
    if not _BRAINFLOW_AVAILABLE:
        raise ImportError(
            "brainflow is not installed. Install with: "
            "`uv add --package rigpa brainflow` "
            "(Phase 3 dependency — not required for Phase 1/2)."
        )
    from brainflow.board_shim import (  # type: ignore[import-not-found,import-untyped,unused-ignore]
        BoardShim,
    )

    return BoardShim


__all__ = [
    "EEGHardwareProtocol",
    "get_brainflow_client",
    "is_brainflow_available",
]
