"""Minimal Moltbook client over Valkey Streams (ADR-028).

The client is intentionally small: it serialises a :class:`MoltbookMessage`
to a string-keyed dict suitable for ``XADD`` and deserialises ``XRANGE``
results back into messages. Channel-level ACLs are enforced by the
underlying Valkey deployment (ADR-028 §4); this client neither bypasses nor
re-implements them.

The dependency on the actual Valkey client is satisfied via the
:class:`~rigpa.core.events.valkey.StreamClient` Protocol, so unit tests can
inject :class:`~rigpa.core.events.valkey.InMemoryStreamClient`.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from rigpa.core.events.valkey import StreamClient
from rigpa.core.moltbook.channels import SPECULATIVE_ONLY, MoltbookChannel


class MoltbookMessage(BaseModel):
    """A single Moltbook envelope (ADR-028).

    The envelope is intentionally narrow: a sender identifier, a payload
    dict, a UUID4 message id, and a UTC timestamp. Channel routing is a
    publish-time concern, not a field on the message body.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    message_id: UUID = Field(default_factory=uuid4)
    sender: str
    payload: dict[str, Any]
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def to_fields(self) -> dict[str, str]:
        """Serialise to the string-keyed dict expected by ``XADD``."""
        return {
            "message_id": str(self.message_id),
            "sender": self.sender,
            "payload": json.dumps(self.payload, sort_keys=True),
            "timestamp": self.timestamp.isoformat(),
        }

    @classmethod
    def from_fields(cls, fields: dict[str, Any]) -> MoltbookMessage:
        """Rehydrate a message from an ``XRANGE`` fields dict.

        ``XRANGE`` returns bytes from a real Redis client; this helper
        decodes them and parses the JSON payload. Strings pass through
        unchanged so the in-memory test client works seamlessly.
        """

        def _decode(value: Any) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8")
            return str(value)

        return cls(
            message_id=UUID(_decode(fields["message_id"])),
            sender=_decode(fields["sender"]),
            payload=json.loads(_decode(fields["payload"])),
            timestamp=datetime.fromisoformat(_decode(fields["timestamp"])),
        )


class MoltbookClient:
    """Async publish + read client for Moltbook channels.

    Parameters
    ----------
    client:
        Any object satisfying the
        :class:`~rigpa.core.events.valkey.StreamClient` Protocol.
    maxlen:
        Optional approximate trimming bound passed through to ``XADD``.
        ``None`` disables stream trimming (caller is responsible for
        retention policy).
    """

    def __init__(self, client: StreamClient, *, maxlen: int | None = None) -> None:
        self._client = client
        self._maxlen = maxlen

    @staticmethod
    def is_speculative(channel: MoltbookChannel) -> bool:
        """Return ``True`` if ``channel`` is speculative-only (ADR-028 §3)."""
        return channel in SPECULATIVE_ONLY

    async def publish(self, channel: MoltbookChannel, message: MoltbookMessage) -> str:
        """Publish ``message`` to ``channel``. Returns the Valkey entry id."""
        entry_id = await self._client.xadd(
            channel.value,
            message.to_fields(),
            maxlen=self._maxlen,
            approximate=True,
        )
        return entry_id

    async def read(
        self, channel: MoltbookChannel, *, count: int | None = None
    ) -> list[MoltbookMessage]:
        """Read all (or up to ``count``) messages from ``channel`` in order."""
        raw = await self._client.xrange(channel.value, count=count)
        return [MoltbookMessage.from_fields(fields) for _entry_id, fields in raw]


__all__ = ["MoltbookClient", "MoltbookMessage"]
