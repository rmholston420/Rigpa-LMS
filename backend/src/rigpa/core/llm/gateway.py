"""LiteLLM gateway with ADR-016 ``workload_hint`` seam.

ADR-016 pins the gateway API surface: callers pass
``workload_hint: Literal["interactive", "batch", "embedding"]`` and the
gateway picks a concrete model that fits the SLO. This module ships the
seam (the callable signature and the ``get_gateway()`` / ``set_gateway()``
accessors) plus a single-backend implementation that routes every hint to
the kernel's local Ollama server via the existing :class:`OllamaClient`.
Recorded as reconciliation D16 (Phase 4).

The aspirational multi-tier router (LiteLLM / SGLang / vLLM per
``docs/MODEL_ROUTING.md``, ADR-016/ADR-045) is intentionally out of scope
here — those ADRs do not exist yet and the runtime targets one Ollama
backend. The class keeps the ``LiteLLMGateway`` name (the seam name, not a
dependency claim) so re-exports and duck-typed test fakes stay stable.

Design notes:

* ``chat()`` is async and network-bound; it delegates to
  ``httpx.AsyncClient`` inside :class:`OllamaClient`.
* Tests and pipeline nodes ``set_gateway(FakeGateway())`` to inject
  deterministic behaviour — no environment variables and no HTTP.
* ``WorkloadHint`` is a ``Literal`` (not an ``Enum``) so JSON-serialised
  request/response payloads stay lower-case strings without adaptor
  glue at the boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import httpx

from rigpa.core.config import settings
from rigpa.core.llm.ollama import OllamaClient, get_ollama_client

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
    """Gateway routing chat completions to a local Ollama backend.

    This is the single-backend implementation (reconciliation D16): every
    ``workload_hint`` resolves to ``settings.ollama_default_model`` served by
    the kernel's :class:`OllamaClient`. The aspirational multi-tier router
    (LiteLLM / SGLang / vLLM per ``docs/MODEL_ROUTING.md``) is out of scope —
    the ADRs it references do not exist yet. Tests replace the process
    gateway via :func:`set_gateway`.
    """

    def __init__(self, client: OllamaClient | None = None) -> None:
        self._client = client

    @property
    def client(self) -> OllamaClient:
        """Return the Ollama client, lazily using the kernel singleton."""
        if self._client is None:
            self._client = get_ollama_client()
        return self._client

    def _resolve_model(self, workload_hint: WorkloadHint) -> str:
        """Map a ``workload_hint`` to a concrete, bare Ollama model id.

        All hints route to ``settings.ollama_default_model`` (single local
        backend). A leading ``ollama/`` provider prefix — used in councillor
        seeds — is stripped since the Ollama REST API wants the bare id.
        """
        del workload_hint
        model = settings.ollama_default_model
        prefix = "ollama/"
        if model.startswith(prefix):
            model = model[len(prefix):]
        return model

    async def chat(
        self,
        messages: list[LLMMessage],
        *,
        workload_hint: WorkloadHint = "interactive",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> LLMResponse:
        """Return a chat completion for ``messages`` at ``workload_hint``.

        Resolves the model from ``workload_hint``, forwards the conversation
        to Ollama ``POST /api/chat``, and maps the completed response back
        into an :class:`LLMResponse`. ``httpx`` transport/status errors and
        malformed-body decode errors (``ValueError`` /
        ``json.JSONDecodeError`` from a 200 with a bad payload) are re-raised
        as :class:`LLMCallError`.
        """
        model = self._resolve_model(workload_hint)
        payload = [{"role": m.role, "content": m.content} for m in messages]
        options: dict[str, Any] = {"temperature": temperature}
        if max_output_tokens is not None:
            options["num_predict"] = max_output_tokens

        try:
            data = await self.client.chat(payload, model=model, **options)
        except httpx.HTTPStatusError as exc:
            raise LLMCallError(
                f"Ollama chat failed with HTTP {exc.response.status_code} "
                f"for model {model!r}: {exc}"
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMCallError(
                f"Ollama chat timed out for model {model!r}: {exc}"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMCallError(
                f"Ollama chat request failed for model {model!r}: {exc}"
            ) from exc
        except ValueError as exc:
            raise LLMCallError(
                f"malformed response from Ollama backend for model {model!r}: {exc}"
            ) from exc

        message = data.get("message") or {}
        content = str(message.get("content", ""))
        resolved_model = str(data.get("model", model))
        finish_reason = str(data.get("done_reason", "stop"))
        return LLMResponse(
            content=content,
            model=resolved_model,
            finish_reason=finish_reason,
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
