"""
rigpa_lms.domains.goals.adapters — BaseAdapter ABC and concrete adapters.
"""
from __future__ import annotations

import asyncio
import subprocess
from abc import ABC, abstractmethod
from typing import Any, Dict

import httpx
import structlog

from rigpa_lms.core.config import settings

log = structlog.get_logger(__name__)


class BaseAdapter(ABC):
    """Abstract base class for all goal execution adapters."""

    name: str = "base"

    @abstractmethod
    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the adapter with the given input. Returns output dict."""
        ...


class MockAdapter(BaseAdapter):
    """No-op adapter used in tests. Never touches real hardware."""

    name = "mock"

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        return {"mock": True, "echo": input_data}


class LLMAdapter(BaseAdapter):
    """Calls the core LLM client to generate a completion."""

    name = "llm"

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        from rigpa_lms.core.llm import get_llm_client

        client = get_llm_client()
        prompt: str = input_data.get("prompt", "")
        model: str = input_data.get("model", settings.ollama_default_model)
        text = await client.generate(prompt=prompt, model=model)
        return {"text": text}


class WebSearchAdapter(BaseAdapter):
    """Calls SearXNG for web search results."""

    name = "web_search"

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        query: str = input_data.get("query", "")
        num_results: int = input_data.get("num_results", 5)
        searxng_url = getattr(settings, "searxng_url", "http://127.0.0.1:8888")
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{searxng_url}/search",
                params={"q": query, "format": "json", "num_results": num_results},
            )
            resp.raise_for_status()
            return resp.json()


class MemoryAdapter(BaseAdapter):
    """Delegates to the memory domain service."""

    name = "memory"

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        from rigpa_lms.domains.memory.service import MemoryService

        svc = MemoryService()
        query: str = input_data.get("query", "")
        user_id: str = input_data.get("user_id", "")
        results = await svc.query_memories(user_id=user_id, query=query)
        return {"memories": results}


class CodeAdapter(BaseAdapter):
    """Executes a Python code snippet in a subprocess."""

    name = "code"

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        code: str = input_data.get("code", "")
        timeout: int = input_data.get("timeout", 30)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: subprocess.run(
                ["python3", "-c", code],
                capture_output=True,
                text=True,
                timeout=timeout,
            ),
        )
        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode,
        }


# Registry — maps adapter name to class
ADAPTER_REGISTRY: Dict[str, type[BaseAdapter]] = {
    "mock": MockAdapter,
    "llm": LLMAdapter,
    "web_search": WebSearchAdapter,
    "memory": MemoryAdapter,
    "code": CodeAdapter,
}


def get_adapter(name: str) -> BaseAdapter:
    cls = ADAPTER_REGISTRY.get(name)
    if cls is None:
        raise ValueError(f"Unknown adapter: {name}")
    return cls()
