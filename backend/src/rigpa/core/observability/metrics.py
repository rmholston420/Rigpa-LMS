"""OpenTelemetry + Prometheus metrics setup (ADR-044).

Two surfaces live here:

* An OTel ``MeterProvider`` so domain code can record metrics via the OTel
  API (``otel.metrics.get_meter``). Spans + metrics are exported over OTLP
  to the LGTM container; when disabled or unreachable, a no-op provider is
  installed.
* A Prometheus ``CollectorRegistry`` consumed by the ``/metrics`` route.
  This is *separate* from the OTel exporter so callers can scrape kernel
  health without an LGTM container running.
"""

from __future__ import annotations

import logging

from opentelemetry import metrics
from opentelemetry.metrics import Meter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from prometheus_client import CollectorRegistry

from rigpa.core.observability.config import ObservabilityConfig

_LOG = logging.getLogger(__name__)
_PROVIDER: MeterProvider | None = None
_REGISTRY: CollectorRegistry = CollectorRegistry()


def configure_metrics(config: ObservabilityConfig) -> None:
    """Install a global OTel ``MeterProvider`` for *config*.

    Idempotent: previous provider is shut down first. The Prometheus
    ``CollectorRegistry`` is constructed lazily at import time and reused
    across reconfigurations so existing collectors keep working.
    """
    global _PROVIDER

    shutdown_metrics()

    resource = Resource.create({"service.name": config.service_name})

    if not config.metrics_enabled or not config.otlp_endpoint:
        _PROVIDER = MeterProvider(resource=resource)
        metrics.set_meter_provider(_PROVIDER)
        return

    readers = []
    try:
        from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
            OTLPMetricExporter,
        )
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

        exporter = OTLPMetricExporter(
            endpoint=config.otlp_endpoint,
            insecure=config.otlp_insecure,
        )
        readers.append(PeriodicExportingMetricReader(exporter))
    except Exception as exc:  # pragma: no cover - defensive path
        _LOG.warning(
            "otel_metric_exporter_unavailable",
            extra={"endpoint": config.otlp_endpoint, "error": str(exc)},
        )

    provider = MeterProvider(resource=resource, metric_readers=readers)
    metrics.set_meter_provider(provider)
    _PROVIDER = provider


def get_meter(name: str = "rigpa-lms") -> Meter:
    """Return an OTel Meter bound to the active provider."""
    return metrics.get_meter(name)


def prometheus_registry() -> CollectorRegistry:
    """Return the process-wide Prometheus ``CollectorRegistry``.

    Held in a module-level singleton so collectors registered at import time
    survive ``configure_metrics()`` calls (which only reconfigure the OTel
    side of the world).
    """
    return _REGISTRY


def shutdown_metrics() -> None:
    """Flush + shut down the active ``MeterProvider``, if any."""
    global _PROVIDER
    if _PROVIDER is None:
        return
    try:
        _PROVIDER.shutdown()
    except Exception as exc:  # pragma: no cover - defensive path
        _LOG.warning("otel_meter_shutdown_failed", extra={"error": str(exc)})
    finally:
        _PROVIDER = None
