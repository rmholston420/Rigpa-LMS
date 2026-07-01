# Rigpa-LMS Service Level Objectives (ADR-044)

These SLOs govern every kernel and plugin surface. They are enforced by
OpenTelemetry span/metric exports to the Grafana LGTM stack. Each row
identifies the measurement source so dashboards can wire alerts directly to
the OTel attribute or Prometheus series.

| Service                     | SLO                              | Measurement              |
|-----------------------------|----------------------------------|--------------------------|
| magi chat first-token       | p95 < 2 s                        | OTel span duration       |
| EventBus publish-to-relay   | p95 < 100 ms                     | `outbox_dispatched_at`   |
| `health_check` any plugin   | p99 < 500 ms                     | `/health` endpoint       |
| `alembic upgrade head`      | < 60 s on cold DB                | CI timer                 |
| Biolink EEG frame e2e       | p50 < 50 ms (Phase 3 target)     | OTel span                |
| Gnosis report               | p99 < 5 min (Phase 4 target)     | OTel span                |

## Error budget

* **0.1 % per month per SLO.** Burn-rate alerts fire when 14-day actual
  exceeds budget; pages PagerDuty at the 2-hour burn-rate ceiling.

## EventBus lag alert

* More than **1000 unrelayed rows** in `events_outbox` triggers a
  `kernel.degraded` event and a Grafana alert (severity: P2).

## Mandatory log keys (ADR-013a)

Every structured log record carries the following five keys; missing values
are emitted as `null` so log shippers see a stable schema:

* `plugin` - originating plugin slug (kernel emits `null`).
* `request_id` - per-request UUID set by middleware.
* `user_id` - principal id from JWT, or `null` for anonymous routes.
* `trace_id` - OTel trace id of the active span.
* `event` - structlog event name (free-form, snake_case).

## Operational notes

* OTLP endpoint default: `http://localhost:4317` (insecure gRPC) - the
  Grafana LGTM container in `infra/podman-compose.yml`.
* When the LGTM stack is unreachable, the kernel falls back to a no-op OTel
  provider so application boot is never gated on observability infra
  (see `rigpa.core.observability.tracing` /
  `rigpa.core.observability.metrics`).
* The Prometheus `/metrics` endpoint is exposed at the application root
  (not under `/api/v1`) so standard `target:port/metrics` scrape configs
  work without rewrite.
