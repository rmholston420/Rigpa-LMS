"""Tests for core/llm.py — OllamaClient, mocked via unittest.mock."""
from __future__ import annotations

import json

import httpx
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from rigpa.core.llm import (
    LiteLLMGateway,
    LLMCallError,
    LLMMessage,
    OllamaClient,
    get_ollama_client,
)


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


# ── LiteLLMGateway (real Ollama routing) ────────────────────────────────────


def _chat_response(content: str, model: str = "llama3.2:3b") -> MagicMock:
    """Build a mocked httpx response for POST /api/chat."""
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "model": model,
        "message": {"role": "assistant", "content": content},
        "done_reason": "stop",
    }
    return mock_resp


@pytest.mark.asyncio
async def test_gateway_chat_round_trip():
    """Successful chat maps content/model and forwards mapped options."""
    client = _make_client()
    gateway = LiteLLMGateway(client=client)
    messages = [
        LLMMessage(role="system", content="be terse"),
        LLMMessage(role="user", content="hi"),
    ]

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = _chat_response("hello there", model="llama3")
        result = await gateway.chat(
            messages, workload_hint="interactive", temperature=0.7, max_output_tokens=128
        )

    assert result.content == "hello there"
    assert result.model == "llama3"
    assert result.finish_reason == "stop"

    _, kwargs = mock_post.call_args
    payload = kwargs["json"]
    assert payload["messages"] == [
        {"role": "system", "content": "be terse"},
        {"role": "user", "content": "hi"},
    ]
    assert payload["options"]["temperature"] == 0.7
    assert payload["options"]["num_predict"] == 128
    await client.close()


@pytest.mark.asyncio
async def test_gateway_omits_num_predict_when_unset():
    """max_output_tokens=None must not emit num_predict."""
    client = _make_client()
    gateway = LiteLLMGateway(client=client)

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = _chat_response("ok")
        await gateway.chat([LLMMessage(role="user", content="x")])

    payload = mock_post.call_args.kwargs["json"]
    assert "num_predict" not in payload["options"]
    assert payload["options"]["temperature"] == 0.0
    await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("hint", ["interactive", "batch"])
async def test_gateway_hint_resolves_default_model(monkeypatch, hint):
    """Both interactive and batch route to settings.ollama_default_model."""
    from rigpa.core.llm import gateway as gateway_mod

    monkeypatch.setattr(gateway_mod.settings, "ollama_default_model", "mymodel:7b")
    client = _make_client()
    gw = LiteLLMGateway(client=client)

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = _chat_response("ok", model="mymodel:7b")
        await gw.chat([LLMMessage(role="user", content="x")], workload_hint=hint)

    assert mock_post.call_args.kwargs["json"]["model"] == "mymodel:7b"
    await client.close()


@pytest.mark.asyncio
async def test_gateway_strips_ollama_prefix(monkeypatch):
    """A leading 'ollama/' prefix is stripped for the bare REST id."""
    from rigpa.core.llm import gateway as gateway_mod

    monkeypatch.setattr(
        gateway_mod.settings, "ollama_default_model", "ollama/llama3.2:3b"
    )
    client = _make_client()
    gw = LiteLLMGateway(client=client)

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = _chat_response("ok")
        await gw.chat([LLMMessage(role="user", content="x")])

    assert mock_post.call_args.kwargs["json"]["model"] == "llama3.2:3b"
    await client.close()


@pytest.mark.asyncio
async def test_gateway_http_status_error_maps_to_llm_call_error():
    client = _make_client()
    gw = LiteLLMGateway(client=client)
    request = httpx.Request("POST", "http://localhost:11434/api/chat")
    response = httpx.Response(500, request=request)

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.HTTPStatusError(
            "server error", request=request, response=response
        )
        with pytest.raises(LLMCallError):
            await gw.chat([LLMMessage(role="user", content="x")])
    await client.close()


@pytest.mark.asyncio
async def test_gateway_timeout_maps_to_llm_call_error():
    client = _make_client()
    gw = LiteLLMGateway(client=client)

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.TimeoutException("timed out")
        with pytest.raises(LLMCallError):
            await gw.chat([LLMMessage(role="user", content="x")])
    await client.close()


@pytest.mark.asyncio
async def test_gateway_malformed_body_maps_to_llm_call_error():
    """A 200 with an unparseable body (json() raises) becomes LLMCallError."""
    client = _make_client()
    gw = LiteLLMGateway(client=client)
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.side_effect = json.JSONDecodeError("Expecting value", "", 0)

    with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp
        with pytest.raises(LLMCallError):
            await gw.chat([LLMMessage(role="user", content="x")])
    await client.close()


@pytest.mark.asyncio
async def test_gateway_lazy_client_uses_singleton():
    """No injected client falls back to the kernel Ollama singleton."""
    gw = LiteLLMGateway()
    assert gw.client is get_ollama_client()
