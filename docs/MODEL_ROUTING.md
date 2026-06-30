# Model Routing — LLM Gateway Priority (ADR-016, ADR-045)

The kernel exposes a single `LLMGateway` seam. Plugins call it; the
gateway routes to the best available backend, monitors health, and falls
back gracefully when a backend is degraded.

This document records the priority order, the health-check contract, and
the routing knobs available to callers.

---

## Priority order (default profile)

| Tier | Backend  | When picked                                                | Notes                                |
| ---- | -------- | ---------------------------------------------------------- | ------------------------------------ |
| 1    | SGLang   | Local high-throughput batch inference; `workload="batch"`. | GPU-resident; fastest hot-path.      |
| 2    | vLLM     | Local interactive single-stream chat.                      | GPU-resident; lower batch ceiling.   |
| 3    | Ollama   | Local CPU/GPU fallback for small models.                   | Always-on; never the first choice.   |
| 4    | LiteLLM  | Remote / proprietary model fallback.                       | Used only when local tiers degraded. |

Routing decisions are emitted as `llm.gateway.route` events (with
`backend`, `workload_hint`, and `latency_ms`) so the dashboard can show
which backend handled a request.

---

## Health-check contract

Every backend implements `LLMClient.is_healthy()` returning `bool`. The
gateway calls `is_healthy()` on a 5 s timer per backend and caches the
result for 5 s. A backend that fails three consecutive checks is marked
**degraded** and skipped until it returns to healthy.

When **all** backends are unhealthy, the gateway:

1. Emits a `kernel.degraded` event with `subsystem="llm_gateway"`.
2. Raises `RuntimeError("no healthy LLM backend")` to the caller within
   2 seconds (chaos-test SLO).
3. Magi and Forge subscribe to `kernel.degraded` and adapt (Magi
   reduces verbosity; Forge queues jobs instead of starting new ones).

---

## Routing knobs

Callers may hint at the desired backend:

- `workload_hint="batch"` prefers SGLang.
- `workload_hint="chat"` prefers vLLM, falling back to Ollama.
- `workload_hint="local_only"` excludes LiteLLM regardless of health.
- `workload_hint="remote_only"` selects LiteLLM exclusively (debug /
  benchmark mode).

Hints are advisory; the gateway honours them only when the preferred
backend is healthy. Otherwise the priority order above wins.

---

## Configuration

The gateway is configured from `secrets.age` plus Pydantic Settings:

- `LITELLM_BASE_URL`, `LITELLM_API_KEY` — required for tier 4.
- `SGLANG_ENDPOINT`, `VLLM_ENDPOINT`, `OLLAMA_ENDPOINT` — local tiers.
- `LLM_GATEWAY_HEALTHCHECK_INTERVAL_S` — default 5 (override for tests).

Missing endpoints simply mark the corresponding tier permanently
degraded; the gateway never fails to boot just because a tier is
unconfigured.

---

## Testing

- Unit: `backend/tests/core/test_llm_gateway.py` covers MockLLMClient
  fixture replay, priority fallback ordering, and the all-unhealthy
  `RuntimeError`.
- Integration: `backend/tests/integration/test_litellm_proxy_mock.py`
  stands up a mock HTTP server speaking the OpenAI format and asserts
  `LiteLLMClient.chat()` round-trips through it.
- Chaos:
  `backend/tests/chaos/test_llm_gateway_all_backends_down.py` asserts
  the 2 s degraded-mode SLO.

---

## References

- ADR-016 — Gateway priority (SGLang → vLLM → Ollama)
- ADR-045 — Build discipline (LiteLLM as remote fallback)
- `docs/SLOS.md` — gateway latency SLOs
- `docs/SECURITY.md` — JWT / mTLS posture for LiteLLM
