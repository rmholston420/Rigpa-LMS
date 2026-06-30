"""Neurolink hardware adapters (Phase 3 prep, ADR-020).

Phase 1 surface
───────────────
* :class:`EEGHardwareProtocol` — the runtime-checkable contract every
  EEG adapter will implement in Phase 3.
* :func:`get_brainflow_client` — lazy accessor for the BrainFlow
  primary adapter; raises :class:`ImportError` with installation
  instructions if ``brainflow`` is not present.
* :class:`MockHardware` — a deterministic in-memory adapter used by
  tests and by ``RIGPA_EEG_SOURCE=mock`` runs.

The :envvar:`RIGPA_EEG_SOURCE` environment variable selects which adapter
the Phase 3 BioLink plugin should use. Accepted values:

``brainflow``  (default in production)
``mock``       (default in tests and local dev without hardware)

Phase 1 does not wire BLE or DSP. This module exists so plugin code can
import the path and so tests can pin the contract.
"""

from __future__ import annotations

from rigpa.domains.neurolink.hardware.brainflow import (
    EEGHardwareProtocol,
    get_brainflow_client,
)
from rigpa.domains.neurolink.hardware.mock import MockHardware

__all__ = [
    "EEGHardwareProtocol",
    "MockHardware",
    "get_brainflow_client",
]
