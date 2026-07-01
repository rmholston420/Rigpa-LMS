"""rigpa.core.llm — kernel-owned LLM plumbing.

Slice 4.3 adds a minimal :class:`~rigpa.core.llm.gateway.LiteLLMGateway`
stub with an ADR-016-compliant ``workload_hint`` seam. The real routing
implementation lands in a late Phase 1 slice; Gnosis stages call the stub
via ``get_gateway()`` so consumers can monkeypatch the ``chat()`` method
without touching plugin code.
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

__all__ = [
    "LLMCallError",
    "LLMMessage",
    "LLMResponse",
    "LiteLLMGateway",
    "WorkloadHint",
    "get_gateway",
    "set_gateway",
]
