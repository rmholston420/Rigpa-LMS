"""rigpa.core.observability - structlog + OpenTelemetry + Prometheus seam.

This is the single front door for runtime telemetry. Domain code never
touches OTel or Prometheus directly; it goes through helpers exported here
so the wiring can swap (Tempo vs Jaeger, push vs scrape) without rippling
out to plugins.

Modules:
    config   - ObservabilityConfig env-driven settings.
    logging  - structlog setup with mandatory correlation keys
               (plugin, request_id, user_id, trace_id, event).
    tracing  - OTel tracer provider; graceful no-op if LGTM is unreachable.
    metrics  - OTel meter provider + Prometheus collector registry.

References:
    - ADR-013a (structlog + correlation keys)
    - ADR-044 (OTel + Grafana LGTM)
    - Phase 1 / Group J / Slice 1.J1
"""

from __future__ import annotations

from rigpa.core.observability.config import ObservabilityConfig
from rigpa.core.observability.logging import (
    MANDATORY_LOG_KEYS,
    bind_request_context,
    clear_request_context,
    configure_structlog,
)
from rigpa.core.observability.metrics import (
    configure_metrics,
    get_meter,
    prometheus_registry,
    shutdown_metrics,
)
from rigpa.core.observability.tracing import (
    configure_tracing,
    get_tracer,
    shutdown_tracing,
)


def configure_observability(
    config: ObservabilityConfig | None = None,
) -> ObservabilityConfig:
    """Configure structlog, tracing, and metrics in one call.

    Args:
        config: Optional override; when omitted, :class:`ObservabilityConfig`
            is built from the process environment.

    Returns:
        The :class:`ObservabilityConfig` that was applied; callers can stash
        it on app state for shutdown hooks.
    """
    effective = config or ObservabilityConfig.from_env()
    configure_structlog(json_logs=effective.json_logs)
    configure_tracing(effective)
    configure_metrics(effective)
    return effective


def shutdown_observability() -> None:
    """Best-effort flush + shutdown of all telemetry providers."""
    shutdown_tracing()
    shutdown_metrics()


__all__ = [
    "MANDATORY_LOG_KEYS",
    "ObservabilityConfig",
    "bind_request_context",
    "clear_request_context",
    "configure_metrics",
    "configure_observability",
    "configure_structlog",
    "configure_tracing",
    "get_meter",
    "get_tracer",
    "prometheus_registry",
    "shutdown_metrics",
    "shutdown_observability",
    "shutdown_tracing",
]
