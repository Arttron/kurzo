# tests/test_embed.py
"""Tests for kit.embed — all fake, no real network."""

import json
import urllib.error

import pytest

from kit.embed import EmbeddingError, embed, embed_one


class _FakeResp:
    """Minimal fake HTTP response with context-manager support."""

    def __init__(self, body_bytes: bytes):
        self._body = body_bytes

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class _Recorder:
    """Records each call to urlopen and returns a synthetic response."""

    def __init__(self):
        self.requests = []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        body = json.loads(req.data.decode())
        embeddings = [[float(len(t)), 1.0] for t in body["input"]]
        return _FakeResp(json.dumps({"embeddings": embeddings}).encode())


# ── tests ────────────────────────────────────────────────────────────


def test_embed_basic(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr("kit.embed.urllib.request.urlopen", recorder)
    result = embed(["a", "bb", "ccc"], url="http://x:1")
    assert result == [[1.0, 1.0], [2.0, 1.0], [3.0, 1.0]]
    assert len(recorder.requests) == 1
    assert recorder.requests[0].full_url == "http://x:1/api/embed"
    body = json.loads(recorder.requests[0].data.decode())
    assert body["model"] == "bge-m3"


def test_batching(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr("kit.embed.urllib.request.urlopen", recorder)
    texts = ["a", "bb", "ccc", "dddd", "eeeee"]
    result = embed(texts, batch_size=2, url="http://x:1")
    assert len(recorder.requests) == 3
    assert result == [
        [1.0, 1.0],
        [2.0, 1.0],
        [3.0, 1.0],
        [4.0, 1.0],
        [5.0, 1.0],
    ]


def test_empty(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr("kit.embed.urllib.request.urlopen", recorder)
    assert embed([]) == []
    assert len(recorder.requests) == 0


def test_urerror_raises_embedding_error(monkeypatch):
    def bad_urlopen(*a, **k):
        raise urllib.error.URLError("down")

    monkeypatch.setattr("kit.embed.urllib.request.urlopen", bad_urlopen)
    with pytest.raises(EmbeddingError, match="http://x:1"):
        embed(["a"], url="http://x:1")


def test_wrong_embedding_count_raises(monkeypatch):
    def bad_urlopen(*a, **k):
        return _FakeResp(json.dumps({"embeddings": [[0.0]]}).encode())

    monkeypatch.setattr("kit.embed.urllib.request.urlopen", bad_urlopen)
    with pytest.raises(EmbeddingError):
        embed(["a", "bb"], url="http://x:1")


def test_config_fallback(monkeypatch):
    monkeypatch.setenv("KIT_OLLAMA_URL", "http://cfg:2")
    recorder = _Recorder()
    monkeypatch.setattr("kit.embed.urllib.request.urlopen", recorder)
    embed(["a"])
    assert recorder.requests[0].full_url == "http://cfg:2/api/embed"


def test_embed_one(monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr("kit.embed.urllib.request.urlopen", recorder)
    result = embed_one("abcd", url="http://x:1")
    assert result == [4.0, 1.0]
