"""domains/integrations/ollama.py — Ollama model management wrapper."""
from __future__ import annotations

import logging

import httpx

from rigpa.core.config import settings
from rigpa.domains.integrations.schemas import OllamaModel

logger = logging.getLogger(__name__)


def _base_url() -> str:
    return str(settings.ollama_base_url).rstrip("/")


async def list_models() -> list[OllamaModel]:
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{_base_url()}/api/tags", timeout=10)
        resp.raise_for_status()
        data = resp.json()
    return [
        OllamaModel(
            name=m["name"],
            size=m.get("size"),
            digest=m.get("digest"),
            modified_at=m.get("modified_at"),
        )
        for m in data.get("models", [])
    ]


async def pull_model(model: str, insecure: bool = False) -> dict:
    payload: dict = {"name": model, "stream": False}
    if insecure:
        payload["insecure"] = True
    async with httpx.AsyncClient(timeout=300) as client:
        resp = await client.post(f"{_base_url()}/api/pull", json=payload)
        resp.raise_for_status()
        return resp.json()


async def delete_model(model: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.delete(f"{_base_url()}/api/delete", json={"name": model})
        resp.raise_for_status()
        return {"deleted": model}
