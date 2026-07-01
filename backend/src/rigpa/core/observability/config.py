"""Observability configuration (ADR-044).

Single env-driven settings model used by every observability submodule.
Reads only ``RIGPA_OTEL_*`` and ``RIGPA_LOG_*`` keys so the rest of the
process keeps its hands off ``os.environ`` for telemetry.

Defaults are tuned for the local Grafana LGTM container described in
ADR-044 (`localhost:4317` OTLP gRPC). When the container is not running,
exporters fall back to a no-op so the application boots regardless.
"""

from __future__ import annotations

import os
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

_DEFAULT_OTLP_ENDPOINT: Final[str] = "http://localhost:4317"
_DEFAULT_SERVICE_NAME: Final[str] = "rigpa-lms"


def _env_bool(key: str, default: bool) -> bool:
    raw = os.environ.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class ObservabilityConfig(BaseModel):
    """Telemetry knobs read from the environment.

    Attributes:
        service_name: ``service.name`` resource attribute attached to every
            OTel signal. Defaults to ``rigpa-lms``.
        otlp_endpoint: gRPC endpoint of the LGTM collector. Empty string
            disables OTel exporters entirely.
        otlp_insecure: Whether to skip TLS on the OTLP channel; defaults to
            ``True`` for the localhost stack.
        tracing_enabled: When ``False``, :func:`configure_tracing` installs
            a no-op tracer provider.
        metrics_enabled: When ``False``, :func:`configure_metrics` installs
            a no-op meter provider but still exposes a Prometheus registry.
        json_logs: Whether structlog emits JSON (production) or
            ConsoleRenderer output (development).
        log_level: Minimum log level passed to
            ``structlog.make_filtering_bound_logger``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    service_name: str = Field(default=_DEFAULT_SERVICE_NAME, min_length=1)
    otlp_endpoint: str = Field(default=_DEFAULT_OTLP_ENDPOINT)
    otlp_insecure: bool = True
    tracing_enabled: bool = True
    metrics_enabled: bool = True
    json_logs: bool = True
    log_level: int = Field(default=20, ge=0)  # logging.INFO

    @classmethod
    def from_env(cls) -> "ObservabilityConfig":
        """Build the config from ``RIGPA_OTEL_*`` / ``RIGPA_LOG_*`` env vars."""
        return cls(
            service_name=os.environ.get("RIGPA_OTEL_SERVICE_NAME", _DEFAULT_SERVICE_NAME),
            otlp_endpoint=os.environ.get("RIGPA_OTEL_OTLP_ENDPOINT", _DEFAULT_OTLP_ENDPOINT),
            otlp_insecure=_env_bool("RIGPA_OTEL_OTLP_INSECURE", True),
            tracing_enabled=_env_bool("RIGPA_OTEL_TRACING_ENABLED", True),
            metrics_enabled=_env_bool("RIGPA_OTEL_METRICS_ENABLED", True),
            json_logs=_env_bool("RIGPA_LOG_JSON", True),
            log_level=int(os.environ.get("RIGPA_LOG_LEVEL", "20")),
        )
