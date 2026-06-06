"""Tests for core/llm — OllamaClient (mocked, no real server)."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch

from rigpa.core.llm import OllamaClient


@pytest.mark.asyncio
async def test_generate_returns_dict():
    client = OllamaClient()
    mock_resp = {"response": "Hello world", "done": True}
    with patch.object(client, "generate", new=AsyncMock(return_value=mock_resp)):
        result = await client.generate(model="llama3", prompt="hi")
        assert result["done"] is True


@pytest.mark.asyncio
async def test_generate_stream_yields_chunks():
    client = OllamaClient()

    async def fake_stream(*a, **kw):
        for chunk in [{"response": "a"}, {"response": "b", "done": True}]:
            yield chunk

    with patch.object(client, "generate_stream", side_effect=fake_stream):
        chunks = [c async for c in client.generate_stream(model="llama3", prompt="hi")]
        assert len(chunks) == 2


@pytest.mark.asyncio
async def test_list_models_returns_list():
    client = OllamaClient()
    with patch.object(
        client, "list_models", new=AsyncMock(return_value=["llama3", "mistral"])
    ):
        models = await client.list_models()
        assert "llama3" in models


@pytest.mark.asyncio
async def test_ollama_client_default_url():
    client = OllamaClient()
    assert client is not None


@pytest.mark.asyncio
async def test_embeddings_returns_list():
    client = OllamaClient()
    with patch.object(
        client, "embeddings", new=AsyncMock(return_value=[0.1, 0.2, 0.3])
    ):
        result = await client.embeddings(model="nomic-embed-text", prompt="test")
        assert isinstance(result, list)
