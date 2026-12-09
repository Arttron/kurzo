"""Tests that chat/embed route through kit.providers.active() when configured."""

import json
import urllib.error
import urllib.request
from unittest import mock

import pytest

from kit import providers
from kit.build_config import BuildConfig
from kit.chat import stream_chat, ChatError
from kit.embed import embed, EmbeddingError


class _FakeResp:
    """Minimal fake urllib response: context manager, iterable over lines, read()."""

    def __init__(self, lines: list[bytes], body: bytes | None = None):
        self.lines = lines
        self.body = body or b""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def __iter__(self):
        return iter(self.lines)

    def read(self):
        return self.body


class _FakeURLOpen:
    """Fake urllib.request.urlopen that records calls and returns preset responses."""

    def __init__(self):
        self.calls: list[tuple] = []
        self._responses: dict[str, object] = {}

    def set_response(self, url_prefix: str, resp):
        self._responses[url_prefix] = resp

    def __call__(self, req, timeout=None):
        self.calls.append((req.full_url, req.data))
        for prefix, resp in self._responses.items():
            if req.full_url.startswith(prefix):
                if callable(resp):
                    return resp(req)
                return resp
        raise urllib.error.URLError("no fake response for " + req.full_url)


# ------------------------------------------------------------------
# 1. Not configured: falls through to Ollama
# ------------------------------------------------------------------

def test_stream_chat_not_configured_uses_ollama(monkeypatch):
    monkeypatch.delenv('KIT_OLLAMA_URL', raising=False)
    fake = _FakeURLOpen()
    ollama_lines = [
        json.dumps({"message": {"content": "hello"}, "done": False}).encode(),
        json.dumps({"message": {"content": " world"}, "done": True}).encode(),
    ]
    fake.set_response("http://127.0.0.1:11434/api/chat", _FakeResp(ollama_lines))

    with mock.patch.object(urllib.request, "urlopen", fake):
        chunks = list(stream_chat("hi", []))
    assert chunks == ["hello", " world"]
    assert len(fake.calls) == 1
    assert fake.calls[0][0] == "http://127.0.0.1:11434/api/chat"


# ------------------------------------------------------------------
# 2. Configured with vLLM: routes through providers
# ------------------------------------------------------------------

def test_stream_chat_configured_vllm():
    build = BuildConfig()
    providers.save(build, "chat", {"kind": "vllm", "url": "http://127.0.0.1:8000", "model": "m"})
    providers.configure(build)

    fake = _FakeURLOpen()
    vllm_lines = [
        b"data: {\"choices\":[{\"delta\":{\"content\":\"hi\"}}]}",
        b"data: {\"choices\":[{\"delta\":{}}]}",
        b"data: [DONE]",
    ]
    fake.set_response("http://127.0.0.1:8000/v1/chat/completions", _FakeResp(vllm_lines))

    with mock.patch.object(urllib.request, "urlopen", fake):
        chunks = list(stream_chat("hi", []))
    assert chunks == ["hi"]
    assert len(fake.calls) == 1
    assert fake.calls[0][0] == "http://127.0.0.1:8000/v1/chat/completions"


# ------------------------------------------------------------------
# 3. Configured embed with OpenAI-compatible
# ------------------------------------------------------------------

def test_embed_configured_openai():
    build = BuildConfig()
    providers.save(build, "embed", {"kind": "openai", "url": "http://127.0.0.1:9000", "model": "text-embedding-3-small"})
    providers.configure(build)

    vec = [0.1, 0.2, 0.3]
    body = json.dumps({
        "data": [{"index": 0, "embedding": vec}],
        "model": "text-embedding-3-small",
    }).encode()

    fake = _FakeURLOpen()
    fake.set_response("http://127.0.0.1:9000/v1/embeddings", _FakeResp([], body=body))

    with mock.patch.object(urllib.request, "urlopen", fake):
        result = embed(["a"])
    assert result == [vec]
    assert len(fake.calls) == 1
    assert fake.calls[0][0] == "http://127.0.0.1:9000/v1/embeddings"


# ------------------------------------------------------------------
# 4. ProviderError becomes ChatError / EmbeddingError
# ------------------------------------------------------------------

def test_provider_error_becomes_chat_error():
    build = BuildConfig()
    providers.save(build, "chat", {"kind": "vllm", "url": "http://127.0.0.1:8000", "model": "m"})
    providers.configure(build)

    def _raise(*a, **kw):
        raise urllib.error.URLError("connection refused")

    with mock.patch.object(urllib.request, "urlopen", _raise):
        with pytest.raises(ChatError, match="connection refused"):
            list(stream_chat("hi", []))


def test_provider_error_becomes_embedding_error():
    build = BuildConfig()
    providers.save(build, "embed", {"kind": "openai", "url": "http://127.0.0.1:9000", "model": "text-embedding-3-small"})
    providers.configure(build)

    def _raise(*a, **kw):
        raise urllib.error.URLError("connection refused")

    with mock.patch.object(urllib.request, "urlopen", _raise):
        with pytest.raises(EmbeddingError, match="connection refused"):
            embed(["a"])
