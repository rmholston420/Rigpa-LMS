"""Valkey Streams adapter for the S2 EventBus relay (ADR-008, ADR-008a).

This module provides a minimal :class:`ValkeyStreamsAdapter` that the
:mod:`rigpa.core.events.relay` worker uses to push outbox rows onto a
Valkey (Redis-compatible) Stream.

The adapter is built around an injectable client protocol so tests can
swap in an in-memory fake (see :class:`InMemoryStreamClient`). The
production client is created from ``redis.asyncio.Redis`` and shares
the connection pool used elsewhere in the kernel.

This module never imports ``redis`` at top level — the dependency stays
optional at import time so unit tests can exercise the adapter without
the package installed.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol, runtime_checkable

__all__ = [
    "InMemoryStreamClient",
    "StreamClient",
    "ValkeyStreamsAdapter",
    "create_valkey_client",
]

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Injectable client Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class StreamClient(Protocol):
    """Subset of redis.asyncio.Redis the relay actually uses."""

    async def xadd(
        self,
        name: str,
        fields: dict[str, Any],
        *,
        maxlen: int | None = ...,
        approximate: bool = ...,
    ) -> str: ...

    async def xrange(
        self,
        name: str,
        min: str = ...,  # noqa: A002 — redis API name
        max: str = ...,  # noqa: A002
        count: int | None = ...,
    ) -> list[tuple[str, dict[str, Any]]]: ...


# ---------------------------------------------------------------------------
# In-memory fake — used by unit tests
# ---------------------------------------------------------------------------


class InMemoryStreamClient:
    """Trivial in-memory replacement for a Valkey client.

    Implements only the two methods the relay needs (``xadd``, ``xrange``).
    Entries are stored as ``(entry_id, fields_dict)`` tuples per stream.
    """

    def __init__(self) -> None:
        self._streams: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        self._seq: int = 0

    async def xadd(
        self,
        name: str,
        fields: dict[str, Any],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> str:
        self._seq += 1
        entry_id = f"0-{self._seq}"
        self._streams.setdefault(name, []).append((entry_id, dict(fields)))
        if maxlen is not None:
            stream = self._streams[name]
            if len(stream) > maxlen:
                del stream[: len(stream) - maxlen]
        return entry_id

    async def xrange(
        self,
        name: str,
        min: str = "-",  # noqa: A002
        max: str = "+",  # noqa: A002
        count: int | None = None,
    ) -> list[tuple[str, dict[str, Any]]]:
        entries = list(self._streams.get(name, []))
        if count is not None:
            entries = entries[:count]
        return entries

    # Convenience for tests
    def stream(self, name: str) -> list[tuple[str, dict[str, Any]]]:
        return list(self._streams.get(name, []))


# ---------------------------------------------------------------------------
# Production adapter
# ---------------------------------------------------------------------------


class ValkeyStreamsAdapter:
    """Push event envelopes to Valkey Streams via an injected client."""

    def __init__(
        self,
        client: StreamClient,
        *,
        stream_prefix: str = "rigpa:events",
        maxlen: int | None = 100_000,
    ) -> None:
        self._client = client
        self._prefix = stream_prefix.rstrip(":")
        self._maxlen = maxlen

    def stream_name(self, event_type: str) -> str:
        """Return the Valkey stream key for a given event type."""
        return f"{self._prefix}:{event_type}"

    async def publish(self, event_type: str, payload_json: str) -> str:
        """Append ``payload_json`` to the stream for ``event_type``.

        Returns the Valkey-assigned entry id.
        """
        stream = self.stream_name(event_type)
        entry_id = await self._client.xadd(
            stream,
            {"payload": payload_json, "event_type": event_type},
            maxlen=self._maxlen,
            approximate=True,
        )
        log.debug("valkey_xadd ok stream=%s id=%s", stream, entry_id)
        return entry_id

    async def read_recent(
        self, event_type: str, *, count: int | None = None
    ) -> list[tuple[str, dict[str, Any]]]:
        """Return recent entries for ``event_type`` (oldest first)."""
        return await self._client.xrange(self.stream_name(event_type), count=count)


# ---------------------------------------------------------------------------
# Lazy factory — keeps ``redis`` import optional
# ---------------------------------------------------------------------------


def create_valkey_client(url: str) -> StreamClient:
    """Construct a real ``redis.asyncio.Redis`` client.

    Imported lazily so unit tests that only exercise
    :class:`InMemoryStreamClient` need not have ``redis`` installed.
    """
    from typing import cast  # noqa: PLC0415 — lazy import is intentional

    from redis.asyncio import Redis  # noqa: PLC0415 — lazy import is intentional

    return cast(StreamClient, Redis.from_url(url, decode_responses=True))
