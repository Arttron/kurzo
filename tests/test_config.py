import os
import pytest
from fastapi.testclient import TestClient

# Import get_settings from kit.config
from kit.config import get_settings

# Helper to clear env
@pytest.fixture(autouse=True)
def clear_env(monkeypatch):
    monkeypatch.delenv("KIT_OLLAMA_URL", raising=False)
    yield
    monkeypatch.delenv("KIT_OLLAMA_URL", raising=False)


def test_default_value():
    settings = get_settings()
    assert settings.ollama_url == "http://127.0.0.1:11434"


def test_custom_url(monkeypatch):
    monkeypatch.setenv("KIT_OLLAMA_URL", "http://ollama:11434/")
    settings = get_settings()
    assert settings.ollama_url == "http://ollama:11434"


def test_blank_env(monkeypatch):
    monkeypatch.setenv("KIT_OLLAMA_URL", "   ")
    settings = get_settings()
    assert settings.ollama_url == "http://127.0.0.1:11434"


def test_invalid_url(monkeypatch):
    monkeypatch.setenv("KIT_OLLAMA_URL", "ftp://x")
    with pytest.raises(ValueError):
        get_settings()


def test_api_config_route(monkeypatch):
    monkeypatch.setenv("KIT_OLLAMA_URL", "http://example:1234")
    from kit.server import create_app
    client = TestClient(create_app())
    resp = client.get("/api/config")
    assert resp.status_code == 200
    assert resp.json() == {"ollama_url": "http://example:1234"}
