"""
rigpa.core.llm
──────────────
Async Ollama HTTP client: generate(), chat(), stream, model management, health.
"""
from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from rigpa.core.config import settings
from rigpa.core.logging import get_logger

log = get_logger(__name__)

__all__ = ["OllamaClient", "get_llm_client"]


class OllamaClient:
    def __init__(
        self,
        base_url: str | None = None,
        default_model: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.default_model = default_model or settings.ollama_default_model
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
        )

    async def generate(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        temperature: float = 0.7,
        stream: bool = False,
        **kwargs: Any,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "prompt": prompt,
            "stream": stream,
            "options": {"temperature": temperature, **kwargs},
        }
        if system:
            payload["system"] = system

        if stream:
            chunks: list[str] = []
            async with self._client.stream("POST", "/api/generate", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if line:
                        data = json.loads(line)
                        chunks.append(data.get("response", ""))
                        if data.get("done"):
                            break
            return "".join(chunks)

        resp = await self._client.post("/api/generate", json=payload)
        resp.raise_for_status()
        return resp.json().get("response", "")

    async def generate_stream(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        temperature: float = 0.7,
    ) -> AsyncGenerator[str, None]:
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "prompt": prompt,
            "stream": True,
            "options": {"temperature": temperature},
        }
        if system:
            payload["system"] = system
        async with self._client.stream("POST", "/api/generate", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line:
                    data = json.loads(line)
                    yield data.get("response", "")
                    if data.get("done"):
                        break

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.7,
        stream: bool = False,
        **kwargs: Any,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": stream,
            "options": {"temperature": temperature, **kwargs},
        }
        if stream:
            chunks: list[str] = []
            async with self._client.stream("POST", "/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if line:
                        data = json.loads(line)
                        chunks.append(data.get("message", {}).get("content", ""))
                        if data.get("done"):
                            break
            return "".join(chunks)
        resp = await self._client.post("/api/chat", json=payload)
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "")

    async def list_models(self) -> list[dict]:
        resp = await self._client.get("/api/tags")
        resp.raise_for_status()
        return resp.json().get("models", [])

    async def pull_model(self, model: str) -> None:
        async with self._client.stream("POST", "/api/pull", json={"name": model}) as resp:
            resp.raise_for_status()
            async for _ in resp.aiter_lines():
                pass

    async def delete_model(self, model: str) -> None:
        resp = await self._client.request("DELETE", "/api/delete", json={"name": model})
        resp.raise_for_status()

    async def is_healthy(self) -> bool:
        try:
            resp = await self._client.get("/api/tags", timeout=5.0)
            return resp.status_code == 200
        except Exception as exc:
            log.warning("ollama_health_check_failed", error=str(exc))
            return False

    async def aclose(self) -> None:
        await self._client.aclose()


_client: OllamaClient | None = None


def get_llm_client() -> OllamaClient:
    global _client  # noqa: PLW0603
    if _client is None:
        _client = OllamaClient()
    return _client
