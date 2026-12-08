# src/kit/providers.py tests
"""Tests for provider configuration, storage, and client helpers (no network)."""

import json
import os
import stat
import tempfile
from http.client import HTTPResponse
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from kit.build_config import BuildConfig
from kit.providers import (
    ProviderError,
    _cache,
    clear_key,
    current,
    defaults,
    embed,
    is_local_url,
    key_path,
    load,
    load_key,
    list_models,
    normalize_url,
    providers_path,
    save,
    save_key,
    stream_chat,
    validate,
    ROLES,
    KINDS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _FakeResp:
    """Context manager that iterates over byte lines and supports read()."""

    def __init__(self, lines: list[bytes]):
        self._lines = lines
        self._pos = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def __iter__(self):
        return iter(self._lines)

    def read(self) -> bytes:
        return b"".join(self._lines)


def _make_http_error(code: int, reason: str):
    exc = urllib.error.HTTPError(
        url='http://x', code=code, msg=reason,
        hdrs={}, fp=None,
    )
    return exc


import urllib.request
import urllib.error


# ---------------------------------------------------------------------------
# normalize_url
# ---------------------------------------------------------------------------

class TestNormalizeUrl:
    def test_strips_trailing_slash(self):
        assert normalize_url('http://h:8000/') == 'http://h:8000'

    def test_strips_trailing_v1(self):
        assert normalize_url('http://h:8000/v1/') == 'http://h:8000'

    def test_strips_v1_no_slash(self):
        assert normalize_url('http://h:8000/v1') == 'http://h:8000'

    def test_no_change(self):
        assert normalize_url('http://h:8000') == 'http://h:8000'

    def test_strips_spaces(self):
        assert normalize_url('  http://h:8000/  ') == 'http://h:8000'


# ---------------------------------------------------------------------------
# is_local_url
# ---------------------------------------------------------------------------

class TestIsLocalUrl:
    def test_localhost(self):
        assert is_local_url('http://localhost:11434') is True

    def test_127_0_0_1(self):
        assert is_local_url('http://127.0.0.1:11434') is True

    def test_192_168(self):
        assert is_local_url('http://192.168.1.5') is True

    def test_10_private(self):
        assert is_local_url('http://10.0.0.2') is True

    def test_dot_local(self):
        assert is_local_url('http://mac.local') is True

    def test_remote_dns(self):
        assert is_local_url('http://api.openai.com') is False

    def test_public_ip(self):
        assert is_local_url('http://8.8.8.8') is False


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------

class TestValidate:
    def test_rejects_bad_kind(self):
        with pytest.raises(ProviderError, match='Unknown'):
            validate({'kind': 'bad', 'url': 'http://localhost', 'model': 'x'}, BuildConfig())

    def test_rejects_empty_model(self):
        with pytest.raises(ProviderError, match='empty'):
            validate({'kind': 'ollama', 'url': 'http://localhost', 'model': ''}, BuildConfig())

    def test_rejects_ftp_url(self):
        with pytest.raises(ProviderError, match='http'):
            validate({'kind': 'ollama', 'url': 'ftp://x', 'model': 'm'}, BuildConfig())

    def test_rejects_remote_when_disabled(self):
        with pytest.raises(ProviderError, match='Remote'):
            validate({'kind': 'ollama', 'url': 'http://api.openai.com', 'model': 'gpt'}, BuildConfig())

    def test_accepts_remote_when_allowed(self):
        fake_build = BuildConfig()
        fake_build._data['modules']['providers'] = {'allow_remote': True}
        ok = validate({'kind': 'ollama', 'url': 'http://api.openai.com', 'model': 'gpt'}, fake_build)
        assert ok['url'] == 'http://api.openai.com'

    def test_rejects_unknown_keys(self):
        with pytest.raises(ProviderError, match='Unknown keys'):
            validate({'kind': 'ollama', 'url': 'http://localhost', 'model': 'x', 'extra': 1}, BuildConfig())


# ---------------------------------------------------------------------------
# Key storage
# ---------------------------------------------------------------------------

class TestKeyStorage:
    def test_round_trip(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        save_key('chat', 'secret123')
        assert load_key('chat') == 'secret123'

    def test_file_mode_0600(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        save_key('embed', 'key')
        p = key_path('embed')
        mode = stat.S_IMODE(os.stat(str(p)).st_mode)
        assert mode == 0o600

    def test_clear_key(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        save_key('chat', 'k')
        clear_key('chat')
        assert load_key('chat') is None

    def test_load_missing(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        assert load_key('chat') is None


# ---------------------------------------------------------------------------
# ProviderError never leaks key
# ---------------------------------------------------------------------------

class TestProviderErrorNoKeyLeak:
    def test_http_401_no_key(self, monkeypatch):
        def fake_open(req, timeout=None):
            raise urllib.error.HTTPError(
                url='http://host/v1/chat', code=401, msg='Unauthorized',
                hdrs={}, fp=BytesIO(b''),
            )
        monkeypatch.setattr(urllib.request, 'urlopen', fake_open)
        cfg = {'kind': 'openai', 'url': 'http://host', 'model': 'gpt',
               'api_key': 'sk-SECRET-KEY-12345'}
        with pytest.raises(ProviderError) as exc_info:
            list(stream_chat(cfg, [{'role': 'user', 'content': 'hi'}]))
        msg = str(exc_info.value)
        assert 'sk-SECRET-KEY-12345' not in msg


# ---------------------------------------------------------------------------
# Ollama stream parsing
# ---------------------------------------------------------------------------

class TestOllamaStream:
    def test_yields_content(self, monkeypatch):
        lines = [
            json.dumps({"message": {"content": "Hello"}}).encode(),
            json.dumps({"message": {"content": " world"}, "done": True}).encode(),
        ]
        monkeypatch.setattr(urllib.request, 'urlopen', lambda r, timeout=None: _FakeResp(lines))
        pieces = list(stream_chat(
            {'kind': 'ollama', 'url': 'http://localhost', 'model': 'llama3'},
            [{'role': 'user', 'content': 'hi'}],
        ))
        assert pieces == ['Hello', ' world']

    def test_error_key_raises(self, monkeypatch):
        lines = [json.dumps({"error": "model not found"}).encode()]
        monkeypatch.setattr(urllib.request, 'urlopen', lambda r, timeout=None: _FakeResp(lines))
        with pytest.raises(ProviderError, match='model not found'):
            list(stream_chat(
                {'kind': 'ollama', 'url': 'http://localhost', 'model': 'x'},
                [{'role': 'user', 'content': 'hi'}],
            ))

    def test_qwen3_think_false(self, monkeypatch):
        captured = None
        def fake_open(req, timeout=None):
            nonlocal captured
            captured = json.loads(req.data.decode())
            return _FakeResp([json.dumps({"message": {"content": "ok"}, "done": True}).encode()])
        monkeypatch.setattr(urllib.request, 'urlopen', fake_open)
        list(stream_chat(
            {'kind': 'ollama', 'url': 'http://localhost', 'model': 'qwen3:14b'},
            [{'role': 'user', 'content': 'hi'}],
        ))
        assert captured['think'] is False


# ---------------------------------------------------------------------------
# OpenAI-compatible SSE parsing
# ---------------------------------------------------------------------------

class TestOpenAISSE:
    def test_yields_content(self, monkeypatch):
        lines = [
            b'data: {"choices": [{"delta": {"content": "Hi"}}]}',
            b'data: {"choices": [{"delta": {"content": " there"}}]}',
            b'data: [DONE]',
        ]
        monkeypatch.setattr(urllib.request, 'urlopen', lambda r, timeout=None: _FakeResp(lines))
        pieces = list(stream_chat(
            {'kind': 'openai', 'url': 'http://host', 'model': 'gpt-4'},
            [{'role': 'user', 'content': 'hi'}],
        ))
        assert pieces == ['Hi', ' there']

    def test_bearer_header(self, monkeypatch):
        captured = None
        def fake_open(req, timeout=None):
            nonlocal captured
            captured = req
            return _FakeResp([
                b'data: {"choices": [{"delta": {"content": "ok"}}]}',
                b'data: [DONE]',
            ])
        monkeypatch.setattr(urllib.request, 'urlopen', fake_open)
        list(stream_chat(
            {'kind': 'openai', 'url': 'http://host', 'model': 'gpt', 'api_key': 'sk-abc'},
            [{'role': 'user', 'content': 'hi'}],
        ))
        assert captured.get_header('Authorization') == 'Bearer sk-abc'

    def test_error_in_sse(self, monkeypatch):
        lines = [b'data: {"error": {"message": "quota exceeded"}}']
        monkeypatch.setattr(urllib.request, 'urlopen', lambda r, timeout=None: _FakeResp(lines))
        with pytest.raises(ProviderError, match='quota'):
            list(stream_chat(
                {'kind': 'openai', 'url': 'http://host', 'model': 'gpt'},
                [{'role': 'user', 'content': 'hi'}],
            ))


# ---------------------------------------------------------------------------
# vLLM qwen3 chat_template_kwargs
# ---------------------------------------------------------------------------

class TestVLLMQwen3:
    def test_sends_chat_template_kwargs(self, monkeypatch):
        captured = None
        def fake_open(req, timeout=None):
            nonlocal captured
            captured = json.loads(req.data.decode())
            return _FakeResp([
                b'data: {"choices": [{"delta": {"content": "ok"}}]}',
                b'data: [DONE]',
            ])
        monkeypatch.setattr(urllib.request, 'urlopen', fake_open)
        list(stream_chat(
            {'kind': 'vllm', 'url': 'http://host', 'model': 'Qwen3-8B'},
            [{'role': 'user', 'content': 'hi'}],
        ))
        assert captured['chat_template_kwargs'] == {'enable_thinking': False}


# ---------------------------------------------------------------------------
# Embed - OpenAI sort by index
# ---------------------------------------------------------------------------

class TestEmbedOpenAI:
    def test_sorts_by_index(self, monkeypatch):
        resp_data = {
            'data': [
                {'index': 1, 'embedding': [0.9, 0.1]},
                {'index': 0, 'embedding': [0.1, 0.9]},
            ]
        }
        monkeypatch.setattr(urllib.request, 'urlopen',
            lambda r, timeout=None: _FakeResp([json.dumps(resp_data).encode()]))
        vectors = embed(
            {'kind': 'openai', 'url': 'http://host', 'model': 'text-embedding-3'},
            ['a', 'b'],
        )
        assert vectors == [[0.1, 0.9], [0.9, 0.1]]


# ---------------------------------------------------------------------------
# list_models
# ---------------------------------------------------------------------------

class TestListModels:
    def test_ollama(self, monkeypatch):
        data = {'models': [{'name': 'llama3'}, {'name': 'bge-m3'}]}
        monkeypatch.setattr(urllib.request, 'urlopen',
            lambda r, timeout=None: _FakeResp([json.dumps(data).encode()]))
        names = list_models({'kind': 'ollama', 'url': 'http://localhost', 'model': 'x'})
        assert names == ['llama3', 'bge-m3']

    def test_openai(self, monkeypatch):
        data = {'data': [{'id': 'gpt-4'}, {'id': 'gpt-3.5'}]}
        monkeypatch.setattr(urllib.request, 'urlopen',
            lambda r, timeout=None: _FakeResp([json.dumps(data).encode()]))
        names = list_models({'kind': 'openai', 'url': 'http://host', 'model': 'x'})
        assert names == ['gpt-4', 'gpt-3.5']


# ---------------------------------------------------------------------------
# load() merges saved over defaults
# ---------------------------------------------------------------------------

class TestLoad:
    def test_merges_saved(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        saved = {
            'chat': {'kind': 'vllm', 'url': 'http://10.0.0.5', 'model': 'custom-chat'},
            'embed': {'kind': 'ollama', 'url': 'http://127.0.0.1:11434', 'model': 'nomic-embed'},
        }
        providers_path().write_text(json.dumps(saved))
        save_key('chat', 'key1')
        result = load(BuildConfig())
        assert result['chat']['kind'] == 'vllm'
        assert result['chat']['model'] == 'custom-chat'
        assert result['chat']['has_key'] is True
        assert result['chat']['remote'] is False  # 10.0.0.5 is private
        assert result['embed']['model'] == 'nomic-embed'
        assert result['embed']['has_key'] is False

    def test_bad_file_ignored(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        providers_path().write_text('not json')
        result = load(BuildConfig())
        assert 'chat' in result
        assert 'embed' in result

    def test_missing_file_uses_defaults(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        result = load(BuildConfig())
        assert result['chat']['kind'] == 'ollama'
        assert result['embed']['kind'] == 'ollama'


# ---------------------------------------------------------------------------
# save() persists
# ---------------------------------------------------------------------------

class TestSave:
    def test_writes_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        cfg = {'kind': 'vllm', 'url': 'http://10.0.0.5', 'model': 'mymodel'}
        result = save(BuildConfig(), 'chat', cfg)
        assert result['kind'] == 'vllm'
        written = json.loads(providers_path().read_text())
        assert written['chat']['model'] == 'mymodel'
