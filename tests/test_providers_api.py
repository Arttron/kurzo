"""Tests for the providers API router and reindexer."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kit import providers
from kit.build_config import BuildConfig
from kit.providers_api import create_providers_router
from kit.reindex import Reindexer


# --- helpers ---

def _app(router):
    app = FastAPI()
    app.include_router(router)
    return app


# --- GET /api/providers ---


class TestGetProviders:
    def test_returns_kinds_and_roles(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.get("/api/providers")
        assert resp.status_code == 200
        body = resp.json()
        assert "ollama" in body["kinds"]
        assert "vllm" in body["kinds"]
        assert "chat" in body["roles"]
        assert "embed" in body["roles"]
        assert body["roles"]["chat"]["kind"] == "ollama"
        assert body["allow_remote"] is False
        assert body["reindex"] is None


# --- PUT /api/providers/{role} ---


class TestPutProvider:
    def test_change_kind_normalizes_url(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.put(
            "/api/providers/chat",
            json={"kind": "vllm", "url": "http://127.0.0.1:8000/v1", "model": "qwen"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["role"] == "chat"
        assert body["kind"] == "vllm"
        assert body["url"] == "http://127.0.0.1:8000"

    def test_remote_url_rejected_when_disabled(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.put(
            "/api/providers/chat",
            json={"kind": "openai", "url": "https://api.example.com", "model": "gpt-4"},
        )
        assert resp.status_code == 400

    def test_bad_role_returns_404(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.put(
            "/api/providers/unknown",
            json={"kind": "ollama", "url": "http://x", "model": "x"},
        )
        assert resp.status_code == 404


# --- Key endpoints ---


class TestKeyEndpoints:
    def test_put_and_delete_key(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))

        # Set key
        resp = client.put(
            "/api/providers/chat/key", json={"api_key": "sk-secret-123"}
        )
        assert resp.status_code == 200
        assert resp.json() == {"role": "chat", "has_key": True}
        assert "sk-secret-123" not in resp.text

        # GET roles shows has_key
        resp = client.get("/api/providers")
        assert resp.status_code == 200
        body = resp.json()
        assert body["roles"]["chat"]["has_key"] is True
        assert "sk-secret-123" not in resp.text

        # DELETE key
        resp = client.delete("/api/providers/chat/key")
        assert resp.status_code == 200
        assert resp.json() == {"role": "chat", "has_key": False}

    def test_empty_key_rejected(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.put(
            "/api/providers/chat/key", json={"api_key": ""}
        )
        assert resp.status_code == 400

    def test_key_with_whitespace_rejected(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.put(
            "/api/providers/chat/key", json={"api_key": "sk secret"}
        )
        assert resp.status_code == 400

    def test_key_too_long(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))
        resp = client.put(
            "/api/providers/chat/key", json={"api_key": "x" * 501}
        )
        assert resp.status_code == 400


# --- POST /api/providers/{role}/test ---


class TestTestEndpoint:
    def test_success(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))

        with patch.object(providers, "list_models", return_value=["qwen3:14b"]):
            resp = client.post(
                "/api/providers/chat/test",
                json={"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "qwen3:14b"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["model_found"] is True

    def test_provider_error(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)
        client = TestClient(_app(router))

        with patch.object(
            providers, "list_models", side_effect=providers.ProviderError("down")
        ):
            resp = client.post(
                "/api/providers/chat/test",
                json={"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "x"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert body["error"] == "down"


# --- Fake registry for reindex tests ---


class FakeIndex:
    def __init__(self):
        self.calls = []

    def index_markdown(self, name, md, max_chars):
        self.calls.append((name, md, max_chars))


class FakeStore:
    def __init__(self):
        self.docs = [{"name": "a.md"}]

    def list(self):
        return self.docs

    def read(self, name):
        return "# A"


class FakeRegistry:
    def __init__(self):
        self._index = FakeIndex()

    def list(self):
        return [{"id": "main"}]

    def store(self, kb_id):
        return FakeStore()

    def index(self, kb_id):
        return self._index


# --- Reindexer integration ---


class TestReindexIntegration:
    def test_embed_change_marks_reindex_needed(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        reg = FakeRegistry()
        reindexer = Reindexer(lambda: reg, build)
        router = create_providers_router(build, reindexer=reindexer)
        client = TestClient(_app(router))

        # Change embed provider
        resp = client.put(
            "/api/providers/embed",
            json={"kind": "vllm", "url": "http://127.0.0.1:8000/v1", "model": "nomic"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["reindex_needed"] is True

        # Run reindex synchronously
        reindexer.run_sync()
        status = reindexer.status()
        assert status["done"] == 1
        assert status["needed"] is False
        assert len(reg._index.calls) == 1

    def test_post_reindex_starts(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        reg = FakeRegistry()
        reindexer = Reindexer(lambda: reg, build)
        router = create_providers_router(build, reindexer=reindexer)
        client = TestClient(_app(router))

        resp = client.post("/api/providers/reindex")
        assert resp.status_code == 202
        body = resp.json()
        assert body["started"] is True

    def test_post_reindex_no_reindexer_returns_409(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
        build = BuildConfig()
        router = create_providers_router(build)  # no reindexer
        client = TestClient(_app(router))
        resp = client.post("/api/providers/reindex")
        assert resp.status_code == 409
