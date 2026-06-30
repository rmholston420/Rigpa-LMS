"""
rigpa_lms.core.llm — Async Ollama HTTP client.

Provides:
    - ``OllamaClient``          async HTTP wrapper around the Ollama REST API
    - ``get_ollama_client()``   lazy singleton accessor
    - ``get_llm_client()``      alias for get_ollama_client() — used by domain layer
    - ``close_ollama_client()`` called on app shutdown
"""

from __future__ import annotations

from typing import Any

import httpx
import structlog

from rigpa_lms.core.config import settings

log = structlog.get_logger(__name__)


class OllamaClient:
    """
    Thin async wrapper around the Ollama HTTP API.

    All methods raise ``httpx.HTTPStatusError`` on non-2xx responses.
    """

    def __init__(self, base_url: str, default_model: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._default_model = default_model
        self._client: httpx.AsyncClient = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(120.0),
        )

    # ── Generation ─────────────────────────────────────────────────────────

    async def generate(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        stream: bool = False,
        **options: Any,
    ) -> dict[str, Any]:
        """
        Call ``POST /api/generate`` and return the full response dict.

        Args:
            prompt:  The user prompt.
            model:   Override the default model.
            system:  Optional system prompt prepended to the conversation.
            stream:  When True, Ollama will stream tokens — not supported
                     here (returns the final concatenated response).
            **options: Extra Ollama options (temperature, top_p, etc.).
        """
        payload: dict[str, Any] = {
            "model": model or self._default_model,
            "prompt": prompt,
            "stream": stream,
        }
        if system:
            payload["system"] = system
        if options:
            payload["options"] = options

        resp = await self._client.post("/api/generate", json=payload)
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    async def generate_text(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        stream: bool = False,
        **options: Any,
    ) -> str:
        """
        Convenience wrapper around ``generate()`` that returns only the
        response text string from the Ollama ``/api/generate`` payload.

        Ollama returns ``{"response": "...", "model": "...", ...}``;
        this method extracts and returns ``response`` as a plain ``str``.
        """
        data = await self.generate(
            prompt=prompt,
            model=model,
            system=system,
            stream=stream,
            **options,
        )
        return str(data.get("response", ""))

    # ── Chat ───────────────────────────────────────────────────────────────

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        stream: bool = False,
        **options: Any,
    ) -> dict[str, Any]:
        """
        Call ``POST /api/chat`` for multi-turn conversation.

        Args:
            messages: List of ``{"role": "user"|"assistant"|"system",
                                  "content": "..."}`` dicts.
            model:    Override the default model.
            stream:   Passed through to Ollama (not streamed in this client).
            **options: Extra Ollama options.
        """
        payload: dict[str, Any] = {
            "model": model or self._default_model,
            "messages": messages,
            "stream": stream,
        }
        if options:
            payload["options"] = options

        resp = await self._client.post("/api/chat", json=payload)
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    # ── Embeddings ─────────────────────────────────────────────────────

    async def embed(
        self,
        input: str | list[str],
        model: str | None = None,
    ) -> dict[str, Any]:
        """Call ``POST /api/embed`` and return embeddings."""
        payload: dict[str, Any] = {
            "model": model or self._default_model,
            "input": input,
        }
        resp = await self._client.post("/api/embed", json=payload)
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    # ── Model management ───────────────────────────────────────────────

    async def list_models(self) -> dict[str, Any]:
        """Call ``GET /api/tags`` and return available models."""
        resp = await self._client.get("/api/tags")
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    async def pull_model(self, name: str) -> dict[str, Any]:
        """Call ``POST /api/pull`` to download a model."""
        resp = await self._client.post("/api/pull", json={"name": name, "stream": False})
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    async def delete_model(self, name: str) -> None:
        """Call ``DELETE /api/delete`` to remove a model."""
        resp = await self._client.request("DELETE", "/api/delete", json={"name": name})
        resp.raise_for_status()

    # ── Health ──────────────────────────────────────────────────────────────────

    async def is_healthy(self) -> bool:
        """Return True if Ollama is reachable and returns a 200 on ``GET /``."""
        try:
            resp = await self._client.get("/")
            return resp.status_code == 200
        except Exception as exc:
            log.warning("ollama_health_check_failed", error=str(exc))
            return False

    # ── Lifecycle ────────────────────────────────────────────────────────────

    async def close(self) -> None:
        """Close the underlying httpx client."""
        await self._client.aclose()


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_ollama_client: OllamaClient | None = None


def get_ollama_client() -> OllamaClient:
    """Return the shared OllamaClient, creating it on first call."""
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = OllamaClient(
            base_url=settings.ollama_base_url,
            default_model=settings.ollama_default_model,
        )
    return _ollama_client


# Alias used throughout the domain layer
get_llm_client = get_ollama_client


async def close_ollama_client() -> None:
    """Close the Ollama client on shutdown."""
    global _ollama_client
    if _ollama_client is not None:
        await _ollama_client.close()
        _ollama_client = None
        log.info("ollama_client_closed")
