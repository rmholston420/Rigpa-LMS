"""Virus-scan hook (Phase 2 Slice 2.4).

Slice 2.4 ships a stub that returns ``True`` (clean) unconditionally. The
real ClamAV / clamd integration lands in a later slice; the hook shape is
frozen now so the ingest state machine can walk through ``VIRUS_SCAN``
without needing to be rewired when the real scanner arrives.

Per Slice 2.4 spec line 304:

    virus-scan hook (stub raises if RIGPA_PLUGIN_KNOWSYS_VIRUSSCAN_ENABLED=true
    and scanner unavailable)

We honour that contract: when ``RIGPA_PLUGIN_KNOWSYS_VIRUSSCAN_ENABLED=true``,
:func:`scan_bytes` raises :class:`VirusScannerUnavailableError` because no
real scanner is wired yet. When the setting is false or absent (default),
we return ``True`` and log a debug pass-through. Callers translate the
raised exception into ``state='FAILED'`` on the ingest job.
"""

from __future__ import annotations

import structlog

log = structlog.get_logger(__name__)


class VirusScanError(Exception):
    """Base class for virus-scan failures."""


class VirusScannerUnavailableError(VirusScanError):
    """Scanner is required by config but not wired in this slice."""


class VirusFoundError(VirusScanError):
    """A real scanner reported the upload as infected.

    Reserved for the future clamd integration; unused this slice.
    """


def scan_bytes(*, file_bytes: bytes, enabled: bool) -> bool:
    """Return ``True`` when the upload is safe to persist.

    Args:
        file_bytes: The raw uploaded bytes to scan. Never inspected in
            the stub — only measured for structured logging.
        enabled: Whether :envvar:`RIGPA_PLUGIN_KNOWSYS_VIRUSSCAN_ENABLED`
            resolved to ``True``. Callers should pull this from
            :class:`rigpa_knowsys.settings.KnowsysSettings`.

    Returns:
        ``True`` when the file is considered clean.

    Raises:
        VirusScannerUnavailableError: ``enabled=True`` but no scanner
            engine has been configured (always the case in Slice 2.4).
    """
    if enabled:
        raise VirusScannerUnavailableError(
            "RIGPA_PLUGIN_KNOWSYS_VIRUSSCAN_ENABLED=true but no scanner "
            "engine is wired yet. Either disable the flag or wait for the "
            "Slice 2.x that ships the clamd integration."
        )
    log.debug(
        "knowsys_virusscan_stub_bypass",
        size_bytes=len(file_bytes),
    )
    return True


__all__ = [
    "VirusFoundError",
    "VirusScanError",
    "VirusScannerUnavailableError",
    "scan_bytes",
]
