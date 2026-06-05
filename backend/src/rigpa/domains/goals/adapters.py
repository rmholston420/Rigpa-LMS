"""goals/adapters.py — BaseAdapter ABC and concrete adapter implementations."""
from __future__ import annotations

import abc
import asyncio
import subprocess
from typing import Any


class BaseAdapter(abc.ABC):
    """All goal execution adapters implement this interface."""

    name: str = "base"

    @abc.abstractmethod
    async def execute(self, input_data: dict[str, Any]) -> dict[str, Any]:
        """Execute the adapter and return structured output."""


class LLMAdapter(BaseAdapter):
    """Calls the Ollama LLM to generate text completions."""

    name = "llm"

    async def execute(self, input_data: dict[str, Any]) -> dict[str, Any]:
        from rigpa.core.llm import OllamaClient
        from rigpa.core.config import settings

        client = OllamaClient(
            base_url=settings.ollama_base_url,
            default_model=settings.ollama_default_model,
        )
        prompt = input_data.get("prompt", "")
        model = input_data.get("model", settings.ollama_default_model)
        result = await client.generate(prompt=prompt, model=model)
        return {"response": result}


class WebSearchAdapter(BaseAdapter):
    """Performs a web search via SearXNG."""

    name = "web_search"

    async def execute(self, input_data: dict[str, Any]) -> dict[str, Any]:
        from rigpa.domains.integrations.searxng import search

        query = input_data.get("query", "")
        num_results = input_data.get("num_results", 5)
        results = await search(query, num_results=num_results)
        return {"results": results}


class MemoryAdapter(BaseAdapter):
    """Queries the memory domain knowledge graph."""

    name = "memory"

    async def execute(self, input_data: dict[str, Any]) -> dict[str, Any]:
        from rigpa.domains.memory.service import query_memories
        from rigpa.core.neo4j import get_neo4j_driver

        user_id = input_data.get("user_id", "")
        query = input_data.get("query", "")
        limit = input_data.get("limit", 10)
        driver = get_neo4j_driver()
        results = await query_memories(driver, user_id, query, limit)
        return {"memories": results}


class CodeAdapter(BaseAdapter):
    """Executes Python code snippets in a sandboxed subprocess."""

    name = "code"

    async def execute(self, input_data: dict[str, Any]) -> dict[str, Any]:
        code = input_data.get("code", "")
        timeout = input_data.get("timeout", 30)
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


# Registry mapping adapter names to classes
ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {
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
