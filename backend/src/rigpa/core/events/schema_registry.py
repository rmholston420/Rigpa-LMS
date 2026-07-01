"""Versioned event-schema registry for the S2 EventBus (ADR-042).

The :class:`SchemaRegistry` maps ``event_type`` strings to Pydantic v2 model
classes. :meth:`SchemaRegistry.validate` is called on the publish hot path,
so it uses ``model_validate()`` (no JSON-Schema evaluation) to keep the
overhead under ~1 ms per event.

Unregistered event types or invalid payloads raise
:class:`SchemaValidationError`, which the kernel bus catches *before*
writing the transactional outbox row — ensuring durable events are
always shape-conformant.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from rigpa.core.events.envelope import EventEnvelope

__all__ = ["SchemaRegistry", "SchemaValidationError"]


class SchemaValidationError(ValueError):
    """Raised when an event payload does not match the registered schema."""


class SchemaRegistry:
    """Registry of versioned event schemas (ADR-042).

    Lookup is by ``event_type`` only — versioning is encoded inside the
    Pydantic model itself (model class lives under
    ``rigpa.protocols.events.<domain>.v1.``). Bumping a schema means
    registering a new model under a new ``event_type`` (or a new registry
    instance for v2+).
    """

    def __init__(self) -> None:
        self._schemas: dict[str, type[BaseModel]] = {}

    # --- mutation ----------------------------------------------------------

    def register(self, event_type: str, schema: type[BaseModel]) -> None:
        """Register ``schema`` as the payload contract for ``event_type``.

        Re-registering the same ``event_type`` overwrites silently — callers
        that want strict uniqueness should check :meth:`is_registered` first.
        """
        self._schemas[event_type] = schema

    # --- introspection -----------------------------------------------------

    def is_registered(self, event_type: str) -> bool:
        return event_type in self._schemas

    def get(self, event_type: str) -> type[BaseModel] | None:
        return self._schemas.get(event_type)

    def registered_types(self) -> list[str]:
        return list(self._schemas.keys())

    def __len__(self) -> int:
        return len(self._schemas)

    def __contains__(self, event_type: object) -> bool:
        return event_type in self._schemas

    # --- validation --------------------------------------------------------

    def validate(self, envelope: EventEnvelope) -> None:
        """Validate ``envelope.payload`` against the registered schema.

        Raises
        ------
        SchemaValidationError
            If ``envelope.event_type`` is not registered, or the payload
            fails Pydantic validation against the registered model.
        """
        schema = self._schemas.get(envelope.event_type)
        if schema is None:
            raise SchemaValidationError(
                f"Unregistered event type: {envelope.event_type!r}. "
                "Register it via SchemaRegistry.register() before publishing."
            )
        try:
            schema.model_validate(envelope.payload)
        except ValidationError as exc:
            raise SchemaValidationError(
                f"Payload for {envelope.event_type!r} failed validation: {exc}"
            ) from exc
