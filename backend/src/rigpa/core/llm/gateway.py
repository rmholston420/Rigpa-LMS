"""LiteLLM gateway stub with ADR-016 ``workload_hint`` seam.

ADR-016 pins the gateway API surface for Phase 1 late-slice routing:
callers pass ``workload_hint: Literal["interactive", "batch", "embedding"]``
and the gateway picks a concrete model + provider that fits the SLO. This
module ships the *seam* (the callable signature and the
``get_gateway()`` / ``set_gateway()`` accessors) so Phase 4 Gnosis stages
can wire against a stable interface today. The real routing implementation
lands in a late Phase 1 slice — until then the default gateway raises
:class:`NotImplementedError` for anything except a monkeypatched
``chat`` in tests. Recorded as reconciliation D16 (Phase 4).

Design notes:

* ``chat()`` is intentionally async: routing to hosted providers is
  network-bound and calls fan out through ``httpx.AsyncClient`` in the
  real implementation.
* The default ``LiteLLMGateway`` has no state and no dependencies. Tests
  and pipeline nodes ``set_gateway(FakeGateway())`` to inject deterministic
  behaviour — no environment variables and no HTTP.
* ``WorkloadHint`` is a ``Literal`` (not an ``Enum``) so JSON-serialised
  request/response payloads stay lower-case strings without adaptor
  glue at the boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = [
    "LLMCallError",
    "LLMMessage",
    "LLMResponse",
    "LiteLLMGateway",
    "WorkloadHint",
    "get_gateway",
    "set_gateway",
]


#: Frozen ADR-016 workload categories. Callers set the hint on every
#: ``chat()`` request; the router picks a concrete provider based on the
#: hint plus the tenant's active SLO. ``interactive`` = user-facing
#: (<3 s p95); ``batch`` = background jobs (no latency SLO); ``embedding``
#: = vectoriser routes (reserved for future gateway-owned embedding).
WorkloadHint = Literal["interactive", "batch", "embedding"]


@dataclass(frozen=True, slots=True)
class LLMMessage:
    """Chat-completion message — role/content pair.

    Roles follow the OpenAI-compatible set (``system`` / ``user`` /
    ``assistant`` / ``tool``). The stub does not enforce a role
    vocabulary; the real gateway will.
    """

    role: str
    content: str


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Chat-completion response.

    The stub returns a bare content string; the real gateway will attach
    the concrete model id, latency metrics, and token counts here.
    """

    content: str
    model: str = "stub"
    finish_reason: str = "stop"


class LLMCallError(RuntimeError):
    """Raised by ``chat()`` when a call cannot be served.

    Distinguishes gateway-level failures (routing, timeouts, no eligible
    model) from downstream provider errors. Pipeline nodes catch this and
    record ``status=ERROR`` on their stage event.
    """


class LiteLLMGateway:
    """Default gateway implementation — a hard-fail stub.

    The real routing implementation lands in Phase 1 (post-Phase-4-3). Until
    then any production call raises ``NotImplementedError`` so an
    unmonkeypatched code path is loud, not silent. Tests replace the
    process gateway via :func:`set_gateway`.
    """

    async def chat(
        self,
        messages: list[LLMMessage],
        *,
        workload_hint: WorkloadHint = "interactive",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> LLMResponse:
        """Return a chat completion for ``messages`` at ``workload_hint``.

        The stub always raises. The real gateway will:

        1. Pick a concrete provider + model id based on ``workload_hint``
           and the active tenant SLO.
        2. Retry on 5xx / rate-limit with jittered backoff.
        3. Emit metrics + tracing spans.
        """
        del messages, workload_hint, temperature, max_output_tokens
        raise NotImplementedError(
            "LiteLLMGateway.chat() is a stub. Real routing lands in a late "
            "Phase 1 slice; tests must call set_gateway(FakeGateway()) to "
            "inject deterministic behaviour."
        )


_gateway: LiteLLMGateway = LiteLLMGateway()


def get_gateway() -> LiteLLMGateway:
    """Return the process-wide gateway singleton.

    Pipeline nodes call this once per request rather than instantiating
    their own gateway so a test can substitute a fake with
    :func:`set_gateway`.
    """
    return _gateway


def set_gateway(gateway: LiteLLMGateway) -> None:
    """Swap the process-wide gateway (tests only).

    Production code should never call this outside kernel bootstrap.
    """
    global _gateway
    _gateway = gateway
