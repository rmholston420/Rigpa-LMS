"""structlog configuration with mandatory correlation keys (ADR-013a).

Every log record carries the five mandatory keys named in ADR-013a:

    plugin, request_id, user_id, trace_id, event

The ``event`` key is produced by structlog itself (it's the first positional
argument to ``logger.info(...)``). The other four flow in via
:func:`bind_request_context` which middleware calls once per request.
``_inject_mandatory_keys`` is a final processor that fills any missing keys
with ``None`` so downstream log shippers see a stable schema.
"""

from __future__ import annotations

import logging
from typing import Any, Final, MutableMapping

import structlog

MANDATORY_LOG_KEYS: Final[tuple[str, ...]] = (
    "plugin",
    "request_id",
    "user_id",
    "trace_id",
    "event",
)
"""ADR-013a mandatory log keys; surfaced for tests and middleware."""


def _inject_mandatory_keys(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Ensure every record carries the five mandatory keys (None if unset)."""
    for key in MANDATORY_LOG_KEYS:
        event_dict.setdefault(key, None)
    return event_dict


def configure_structlog(json_logs: bool = True, log_level: int = logging.INFO) -> None:
    """Install the structlog processor chain.

    Args:
        json_logs: ``True`` emits JSON (production); ``False`` uses
            ConsoleRenderer for local development.
        log_level: stdlib logging level used by the filtering wrapper.
    """
    shared: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _inject_mandatory_keys,
    ]
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if json_logs else structlog.dev.ConsoleRenderer()
    )

    structlog.configure(
        processors=[*shared, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(format="%(message)s", level=log_level)


def bind_request_context(
    *,
    request_id: str | None = None,
    user_id: str | None = None,
    plugin: str | None = None,
    trace_id: str | None = None,
) -> None:
    """Bind correlation keys to the current contextvar scope.

    Intended to be called from FastAPI middleware exactly once per request.
    Any key passed as ``None`` is left unchanged so callers can layer
    bindings (e.g. middleware sets ``request_id`` then a plugin sets
    ``plugin``).
    """
    bindings: dict[str, Any] = {}
    if request_id is not None:
        bindings["request_id"] = request_id
    if user_id is not None:
        bindings["user_id"] = user_id
    if plugin is not None:
        bindings["plugin"] = plugin
    if trace_id is not None:
        bindings["trace_id"] = trace_id
    if bindings:
        structlog.contextvars.bind_contextvars(**bindings)


def clear_request_context() -> None:
    """Reset every contextvar binding; safe to call when no scope is active."""
    structlog.contextvars.clear_contextvars()
