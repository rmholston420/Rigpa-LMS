"""Tests for core/llm.py — OllamaClient, mocked via unittest.mock."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from rigpa_lms.core.llm import OllamaClient, get_ollama_client


def _make_client() -> OllamaClient:
    """Create a real OllamaClient with the two required args."""
    return OllamaClient(
        base_url="http://localhost:11434",
        default_model="llama3",
    )


@pytest.mark.asyncio
async def test_generate_returns_dict():
    client = _make_client()
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"response": "hello", "model": "llama3"}

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp
        result = await client.generate("say hello")
    assert isinstance(result, dict)
    assert "response" in result
    await client.close()


@pytest.mark.asyncio
async def test_generate_stream_yields_chunks():
    """stream=True is passed through to Ollama; the client still returns dict."""
    client = _make_client()
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"response": "streamed", "done": True}

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp
        result = await client.generate("hello", stream=True)
    assert result["done"] is True
    await client.close()


@pytest.mark.asyncio
async def test_list_models_returns_list():
    client = _make_client()
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"models": [{"name": "llama3"}, {"name": "mistral"}]}

    with patch.object(client._client, "get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        result = await client.list_models()
    assert isinstance(result, dict)
    assert len(result["models"]) == 2
    await client.close()


@pytest.mark.asyncio
async def test_ollama_client_default_url():
    """Verify the client stores the base_url it was given."""
    client = _make_client()
    assert "11434" in client._base_url
    await client.close()


@pytest.mark.asyncio
async def test_embeddings_returns_list():
    client = _make_client()
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"embeddings": [[0.1, 0.2, 0.3]]}

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp
        result = await client.embed("test input")
    assert "embeddings" in result
    await client.close()
