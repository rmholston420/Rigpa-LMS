"""
rigpa_lms.core.logging — Structured JSON logging via structlog.

Call ``configure_logging()`` once at application startup (inside
``lifespan``) before any other module emits log records.
"""

from __future__ import annotations

import logging

import structlog


def configure_logging(json_logs: bool = True) -> None:
    """
    Configure structlog for the application.

    Args:
        json_logs: Emit JSON (production). When False, use the
                   human-readable ConsoleRenderer (development).
    """
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
    ]

    if json_logs:
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )

    # Also configure stdlib logging so third-party libraries respect the level
    logging.basicConfig(
        format="%(message)s",
        level=logging.INFO,
    )
