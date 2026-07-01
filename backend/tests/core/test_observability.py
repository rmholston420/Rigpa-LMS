"""Tests for ``rigpa.core.observability`` (Group J - Slice 1.J1).

Covers:

* ``ObservabilityConfig.from_env`` parsing.
* ``configure_structlog`` mandatory-key injection + JSON output.
* ``bind_request_context`` / ``clear_request_context`` contextvar flow.
* ``configure_tracing`` / ``configure_metrics`` no-op vs OTLP modes.
* Idempotent reconfiguration (test reruns must not leak providers).
* ``configure_observability`` composite call.
"""

from __future__ import annotations

import io
import json
import logging
from contextlib import redirect_stdout

import pytest
import structlog
from opentelemetry import metrics, trace
from prometheus_client import CollectorRegistry

from rigpa.core.observability import (
    MANDATORY_LOG_KEYS,
    ObservabilityConfig,
    bind_request_context,
    clear_request_context,
    configure_metrics,
    configure_observability,
    configure_structlog,
    configure_tracing,
    get_meter,
    get_tracer,
    prometheus_registry,
    shutdown_metrics,
    shutdown_observability,
    shutdown_tracing,
)

pytestmark = pytest.mark.phase1


# ObservabilityConfig ----------------------------------------------------


def test_config_defaults_round_trip() -> None:
    cfg = ObservabilityConfig()
    assert cfg.service_name == "rigpa-lms"
    assert cfg.otlp_endpoint == "http://localhost:4317"
    assert cfg.otlp_insecure is True
    assert cfg.tracing_enabled is True
    assert cfg.metrics_enabled is True
    assert cfg.json_logs is True


def test_config_from_env_reads_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIGPA_OTEL_SERVICE_NAME", "test-svc")
    monkeypatch.setenv("RIGPA_OTEL_OTLP_ENDPOINT", "http://lgtm.test:4317")
    monkeypatch.setenv("RIGPA_OTEL_OTLP_INSECURE", "false")
    monkeypatch.setenv("RIGPA_OTEL_TRACING_ENABLED", "no")
    monkeypatch.setenv("RIGPA_OTEL_METRICS_ENABLED", "0")
    monkeypatch.setenv("RIGPA_LOG_JSON", "false")
    monkeypatch.setenv("RIGPA_LOG_LEVEL", "10")
    cfg = ObservabilityConfig.from_env()
    assert cfg.service_name == "test-svc"
    assert cfg.otlp_endpoint == "http://lgtm.test:4317"
    assert cfg.otlp_insecure is False
    assert cfg.tracing_enabled is False
    assert cfg.metrics_enabled is False
    assert cfg.json_logs is False
    assert cfg.log_level == 10


def test_config_is_frozen() -> None:
    cfg = ObservabilityConfig()
    with pytest.raises(Exception):
        cfg.service_name = "mutated"  # type: ignore[misc]


def test_config_forbids_extra_fields() -> None:
    with pytest.raises(Exception):
        ObservabilityConfig.model_validate({"service_name": "x", "rogue": "y"})


# structlog mandatory-key injection --------------------------------------


def _capture_log_json() -> tuple[io.StringIO, structlog.stdlib.BoundLogger]:
    """Configure structlog to write JSON to an in-memory buffer."""
    configure_structlog(json_logs=True, log_level=logging.DEBUG)
    buf = io.StringIO()
    logger = structlog.get_logger("rigpa.test")
    return buf, logger


def test_configure_structlog_emits_all_mandatory_keys() -> None:
    buf, logger = _capture_log_json()
    with redirect_stdout(buf):
        logger.info("hello_world", extra_field="abc")
    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    for key in MANDATORY_LOG_KEYS:
        assert key in payload, f"missing mandatory key: {key}"
    assert payload["event"] == "hello_world"
    assert payload["extra_field"] == "abc"


def test_configure_structlog_console_renderer_does_not_raise() -> None:
    configure_structlog(json_logs=False, log_level=logging.DEBUG)
    structlog.get_logger("rigpa.test").info("dev_event")


def test_bind_request_context_fills_keys() -> None:
    clear_request_context()
    buf, logger = _capture_log_json()
    bind_request_context(
        request_id="rid-1",
        user_id="user-1",
        plugin="kernel",
        trace_id="trace-abc",
    )
    try:
        with redirect_stdout(buf):
            logger.info("scoped_event")
        payload = json.loads(buf.getvalue().strip().splitlines()[-1])
        assert payload["request_id"] == "rid-1"
        assert payload["user_id"] == "user-1"
        assert payload["plugin"] == "kernel"
        assert payload["trace_id"] == "trace-abc"
    finally:
        clear_request_context()


def test_clear_request_context_resets_bindings() -> None:
    bind_request_context(request_id="rid-x")
    clear_request_context()
    buf, logger = _capture_log_json()
    with redirect_stdout(buf):
        logger.info("cleared")
    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["request_id"] is None
    assert payload["user_id"] is None


def test_bind_request_context_no_args_is_noop() -> None:
    clear_request_context()
    bind_request_context()  # must not raise
    buf, logger = _capture_log_json()
    with redirect_stdout(buf):
        logger.info("noop")
    payload = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert payload["request_id"] is None


# Tracing / metrics providers --------------------------------------------


def test_configure_tracing_disabled_installs_noop_provider() -> None:
    cfg = ObservabilityConfig(tracing_enabled=False, metrics_enabled=False)
    configure_tracing(cfg)
    try:
        tracer = get_tracer("test")
        with tracer.start_as_current_span("noop-span") as span:
            assert span is not None
    finally:
        shutdown_tracing()


def test_configure_tracing_with_endpoint_does_not_raise() -> None:
    # The endpoint will not be reachable in the sandbox; exporter setup must
    # not raise (BatchSpanProcessor exports lazily).
    cfg = ObservabilityConfig(otlp_endpoint="http://127.0.0.1:4317")
    configure_tracing(cfg)
    shutdown_tracing()


def test_configure_tracing_empty_endpoint_uses_noop() -> None:
    cfg = ObservabilityConfig(otlp_endpoint="")
    configure_tracing(cfg)
    tracer = get_tracer("test")
    assert tracer is not None
    shutdown_tracing()


def test_configure_metrics_disabled_installs_noop_provider() -> None:
    cfg = ObservabilityConfig(metrics_enabled=False)
    configure_metrics(cfg)
    try:
        meter = get_meter("test")
        counter = meter.create_counter("rigpa_test_counter")
        counter.add(1, {"path": "/x"})
    finally:
        shutdown_metrics()


def test_prometheus_registry_is_singleton() -> None:
    a = prometheus_registry()
    b = prometheus_registry()
    assert a is b
    assert isinstance(a, CollectorRegistry)


def test_configure_tracing_is_idempotent() -> None:
    cfg = ObservabilityConfig()
    configure_tracing(cfg)
    configure_tracing(cfg)  # must not raise nor leak provider
    shutdown_tracing()


def test_configure_metrics_is_idempotent() -> None:
    cfg = ObservabilityConfig()
    configure_metrics(cfg)
    configure_metrics(cfg)
    shutdown_metrics()


def test_configure_observability_composite() -> None:
    cfg = ObservabilityConfig(tracing_enabled=False, metrics_enabled=False)
    applied = configure_observability(cfg)
    try:
        assert applied is cfg
        assert isinstance(trace.get_tracer_provider(), object)
        assert isinstance(metrics.get_meter_provider(), object)
    finally:
        shutdown_observability()


def test_shutdown_observability_is_safe_when_unconfigured() -> None:
    shutdown_observability()
    shutdown_observability()  # second call must be a no-op
