"""OpenTelemetry tracing setup (ADR-044).

Configures a TracerProvider that exports spans over OTLP/gRPC to the
Grafana LGTM container. When the collector is unreachable or tracing is
disabled, this module installs a no-op provider so application startup
never fails on observability.
"""

from __future__ import annotations

import logging

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Tracer

from rigpa.core.observability.config import ObservabilityConfig

_LOG = logging.getLogger(__name__)
_PROVIDER: TracerProvider | None = None


def configure_tracing(config: ObservabilityConfig) -> None:
    """Install a global TracerProvider configured for *config*.

    Idempotent: calling twice replaces the previous provider after best-effort
    shutdown so test suites can reconfigure freely.
    """
    global _PROVIDER

    shutdown_tracing()

    if not config.tracing_enabled or not config.otlp_endpoint:
        # Install a vanilla TracerProvider with no exporters so callers still
        # get a usable Tracer (spans go nowhere, but no exceptions raised).
        _PROVIDER = TracerProvider(resource=Resource.create({"service.name": config.service_name}))
        trace.set_tracer_provider(_PROVIDER)
        return

    provider = TracerProvider(resource=Resource.create({"service.name": config.service_name}))
    try:
        # Imported lazily so test environments without the grpc exporter
        # installed (or with a broken protobuf) still let the rest of
        # observability boot.
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )

        exporter = OTLPSpanExporter(
            endpoint=config.otlp_endpoint,
            insecure=config.otlp_insecure,
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))
    except Exception as exc:  # pragma: no cover - defensive path
        _LOG.warning(
            "otel_trace_exporter_unavailable",
            extra={"endpoint": config.otlp_endpoint, "error": str(exc)},
        )

    trace.set_tracer_provider(provider)
    _PROVIDER = provider


def get_tracer(name: str = "rigpa-lms") -> Tracer:
    """Return a tracer bound to the active provider."""
    return trace.get_tracer(name)


def shutdown_tracing() -> None:
    """Flush + shut down the active TracerProvider, if any."""
    global _PROVIDER
    if _PROVIDER is None:
        return
    try:
        _PROVIDER.shutdown()
    except Exception as exc:  # pragma: no cover - defensive path
        _LOG.warning("otel_tracer_shutdown_failed", extra={"error": str(exc)})
    finally:
        _PROVIDER = None
