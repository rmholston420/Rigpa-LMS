"""rigpa.core.llm — kernel-owned LLM plumbing.

Two facets, side by side:

* **Legacy Ollama singleton** — :class:`OllamaClient` and the
  ``get_ollama_client`` / ``get_llm_client`` / ``close_ollama_client``
  accessors used by the ``rigpa.domains.*`` layer and by
  :mod:`rigpa.main` at app start/stop. Implementation lives in
  :mod:`rigpa.core.llm.ollama`.
* **Slice 4.3 gateway seam** — :class:`LiteLLMGateway` with an
  ADR-016-compliant ``workload_hint``. The stub raises
  :class:`NotImplementedError` from ``chat()``; the real routing
  implementation lands in a late Phase 1 slice. Consumers call
  :func:`get_gateway` so tests can inject a fake via
  :func:`set_gateway` without touching plugin code.

Both facets are re-exported here so callers can keep writing
``from rigpa.core.llm import <symbol>`` regardless of which
sub-module owns it.
"""

from __future__ import annotations

from rigpa.core.llm.gateway import (
    LiteLLMGateway,
    LLMCallError,
    LLMMessage,
    LLMResponse,
    WorkloadHint,
    get_gateway,
    set_gateway,
)
from rigpa.core.llm.ollama import (
    OllamaClient,
    close_ollama_client,
    get_llm_client,
    get_ollama_client,
)

__all__ = [
    # Legacy Ollama singleton
    "OllamaClient",
    "close_ollama_client",
    "get_llm_client",
    "get_ollama_client",
    # Slice 4.3 gateway
    "LLMCallError",
    "LLMMessage",
    "LLMResponse",
    "LiteLLMGateway",
    "WorkloadHint",
    "get_gateway",
    "set_gateway",
]
