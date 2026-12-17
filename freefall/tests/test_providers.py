import json

import httpx
import pytest

from freefall.config import ModelConfig
from freefall.providers import ProviderError
from freefall.providers.ollama import OllamaProvider
from freefall.providers.openai_compat import OpenAICompatProvider

REPLY = '{"intent": "x", "actions": []}'


def mock(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ollama_request_shape():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": REPLY}})

    p = OllamaProvider(ModelConfig())
    p.client = mock(handler)
    assert p.complete("SYS", "USER", "IMG") == REPLY
    body = seen["body"]
    assert seen["url"] == "http://localhost:11434/api/chat"
    assert body["format"] == "json" and body["stream"] is False
    assert body["messages"][1] == {"role": "user", "content": "USER", "images": ["IMG"]}
    assert p.coordinate_space == "norm1000"  # qwen3-vl
    assert OllamaProvider(ModelConfig(model="qwen2.5vl:7b")).coordinate_space == "pixel"


def test_ollama_missing_model_message():
    p = OllamaProvider(ModelConfig(model="nope"))
    p.client = mock(lambda r: httpx.Response(404, json={"error": "not found"}))
    with pytest.raises(ProviderError, match="ollama pull nope"):
        p.complete("s", "u", "i")


def test_openai_compat_request_shape(monkeypatch):
    monkeypatch.setenv("MY_KEY", "sk-test")
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": REPLY}}]})

    p = OpenAICompatProvider(ModelConfig(provider="openai", model="m", api_key_env="MY_KEY",
                                         base_url="https://example.test/v1"))
    p.client = mock(handler)
    assert p.complete("SYS", "USER", "IMG") == REPLY
    assert seen["auth"] == "Bearer sk-test"
    content = seen["body"]["messages"][1]["content"]
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,IMG"
    assert seen["body"]["response_format"] == {"type": "json_object"}


def test_anthropic_request_through_real_sdk(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    httpx2 = pytest.importorskip("httpx2")  # the SDK's HTTP client
    from freefall.providers.anthropic_provider import AnthropicProvider

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    seen = {}

    def handler(request):
        seen["beta"] = request.headers.get("anthropic-beta")
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": REPLY}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    p = AnthropicProvider(ModelConfig(provider="anthropic", model="claude-opus-5-5"))
    p.client = anthropic.Anthropic(
        api_key="sk-ant-test", http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )
    assert p.complete("SYS", "USER", "IMG") == REPLY
    body = seen["body"]
    assert seen["beta"] == "server-side-fallback-2026-07-01"
    assert body["fallbacks"] == "default"
    assert body["output_config"] == {"effort": "low"}
    assert body["system"] == "SYS"
    assert body["messages"][0]["content"][0]["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "IMG"}
    assert "temperature" not in body and "thinking" not in body
    assert p.image_size(3840, 2160) == p.image_size(3840, 2160)  # deterministic
    w, h = p.image_size(3840, 2160)
    assert w <= 2576 and -(-w // 28) * -(-h // 28) <= 4784
