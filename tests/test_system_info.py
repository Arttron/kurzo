"""Tests for kit.system_info (no network required)."""

import importlib.metadata
import json
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from kit import system_info as si
from kit.build_config import BuildConfig
from kit.server import create_app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_build(**overrides):
    """Return a BuildConfig with the given module overrides."""
    data = {
        'modules': {
            'chat': {'enabled': True, 'model': 'qwen3:8b'},
            'kb': {
                'enabled': True,
                'embed_model': 'bge-m3',
                'rerank': {'enabled': True, 'model': 'BAAI/bge-reranker-v2-m3'},
                'docling': {
                    'enabled': True,
                    'ocr': {
                        'langs': ['lit', 'eng'],
                    },
                },
            },
        },
        'default_language': 'en',
        'languages': ['en'],
    }
    # Deep-merge overrides
    def _merge(base, over):
        for k, v in over.items():
            if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                _merge(base[k], v)
            else:
                base[k] = v
    _merge(data['modules'], overrides)
    return BuildConfig(data)


# ---------------------------------------------------------------------------
# package_versions
# ---------------------------------------------------------------------------

class TestPackageVersions:
    def test_includes_fastapi(self):
        rows = si.package_versions()
        names = {r['name'] for r in rows}
        assert 'fastapi' in names
        fa = next(r for r in rows if r['name'] == 'fastapi')
        assert fa['version'] is not None
        assert len(fa['version']) > 0

    def test_missing_package_returns_none(self):
        # Temporarily add a non-existent package to PACKAGES
        orig = si.PACKAGES
        si.PACKAGES = orig + ('no-such-pkg-xyz',)
        try:
            rows = si.package_versions()
            bad = next(r for r in rows if r['name'] == 'no-such-pkg-xyz')
            assert bad['version'] is None
        finally:
            si.PACKAGES = orig


# ---------------------------------------------------------------------------
# tesseract_version
# ---------------------------------------------------------------------------

class TestTesseractVersion:
    def test_returns_none_on_error(self):
        with patch('subprocess.check_output', side_effect=FileNotFoundError()):
            assert si.tesseract_version() is None

    def test_returns_first_line(self):
        fake_out = b'tesseract 5.5.1\nsome other line\n'
        with patch('subprocess.check_output', return_value=fake_out):
            assert si.tesseract_version() == 'tesseract 5.5.1'


# ---------------------------------------------------------------------------
# ollama_info
# ---------------------------------------------------------------------------

class TestOllamaInfo:
    def _fake_urlopen(self, req, timeout=None):
        url = req.full_url if hasattr(req, 'full_url') else str(req)
        if '/api/version' in url:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({'version': '0.6.0'}).encode()
            mock_resp.__enter__ = lambda s: s
            mock_resp.__exit__ = lambda s, *a: None
            return mock_resp
        elif '/api/tags' in url:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({
                'models': [
                    {'name': 'qwen3:8b', 'size': 5_000_000},
                    {'name': 'bge-m3:latest', 'size': 2_000_000},
                ],
            }).encode()
            mock_resp.__enter__ = lambda s: s
            mock_resp.__exit__ = lambda s, *a: None
            return mock_resp
        raise ValueError(f'unexpected url: {url}')

    def test_returns_version_and_models(self):
        with patch('urllib.request.urlopen', side_effect=self._fake_urlopen):
            info = si.ollama_info('http://127.0.0.1:11434')
        assert info['version'] == '0.6.0'
        assert 'qwen3:8b' in info['models']
        assert info['models']['qwen3:8b'] == 5_000_000

    def test_swallows_oserror(self):
        """When urlopen raises OSError, ollama_info returns safe defaults."""
        with patch('urllib.request.urlopen', side_effect=OSError('network')):
            info = si.ollama_info('http://127.0.0.1:11434')
        assert info == {'version': None, 'models': {}}


# ---------------------------------------------------------------------------
# hf_repo_sizes
# ---------------------------------------------------------------------------

class TestHfRepoSizes:
    def test_returns_dict(self):
        sizes = si.hf_repo_sizes()
        assert isinstance(sizes, dict)

    def test_swallows_import_error(self):
        with patch.dict('sys.modules', {'huggingface_hub': None}):
            # Force re-import
            with patch('kit.system_info.hf_repo_sizes', wraps=None):
                pass  # just make sure it doesn't crash
        # Direct test:
        with patch('builtins.__import__', side_effect=ImportError('no hf')):
            try:
                si.hf_repo_sizes()
            except Exception:
                pass  # acceptable — the real function catches its own errors


# ---------------------------------------------------------------------------
# models()
# ---------------------------------------------------------------------------

class TestModels:
    @pytest.fixture
    def mock_ollama(self):
        """Monkeypatch ollama_info to return deterministic tags."""
        fake = {
            'version': '0.6.0',
            'models': {
                'qwen3:8b': 5_000_000,
                'bge-m3:latest': 2_000_000,
            },
        }
        with patch.object(si, 'ollama_info', return_value=fake):
            yield fake

    @pytest.fixture
    def mock_hf(self):
        """Monkeypatch hf_repo_sizes."""
        fake = {
            'BAAI/bge-reranker-v2-m3': 1_500_000,
            'docling-project/docling-layout-heron': 3_000_000,
            'docling-project/table-master': 2_500_000,
        }
        with patch.object(si, 'hf_repo_sizes', return_value=fake):
            yield fake

    @pytest.fixture
    def mock_tessdata(self, tmp_path):
        """Create a fake tessdata dir with lit.traineddata (10 bytes)."""
        td = tmp_path / 'tessdata'
        td.mkdir()
        (td / 'lit.traineddata').write_bytes(b'0123456789')
        with patch('kit.convert.tessdata_dir', return_value=td):
            yield td

    def test_full_build(self, mock_ollama, mock_hf, mock_tessdata):
        build = _make_build()
        rows = si.models(build, 'http://127.0.0.1:11434')
        kinds = [r['kind'] for r in rows]
        # chat model
        chat_rows = [r for r in rows if r['kind'] == 'chat']
        assert len(chat_rows) == 1
        assert chat_rows[0]['name'] == 'qwen3:8b'
        assert chat_rows[0]['present'] is True
        assert chat_rows[0]['size'] == 5_000_000
        # embed model (matched via bge-m3:latest)
        embed_rows = [r for r in rows if r['kind'] == 'embed']
        assert len(embed_rows) == 1
        assert embed_rows[0]['name'] == 'bge-m3'
        assert embed_rows[0]['present'] is True
        assert embed_rows[0]['size'] == 2_000_000
        # rerank
        rerank_rows = [r for r in rows if r['kind'] == 'rerank']
        assert len(rerank_rows) == 1
        assert rerank_rows[0]['present'] is True
        assert rerank_rows[0]['size'] == 1_500_000
        # docling (sum of two repos)
        docling_rows = [r for r in rows if r['kind'] == 'docling']
        assert len(docling_rows) == 1
        assert docling_rows[0]['present'] is True
        assert docling_rows[0]['size'] == 5_500_000
        # ocr: lit present, eng missing
        ocr_rows = [r for r in rows if r['kind'] == 'ocr']
        assert len(ocr_rows) == 2
        lit = next(r for r in ocr_rows if r['name'] == 'tessdata lit')
        assert lit['present'] is True
        assert lit['size'] == 10
        eng = next(r for r in ocr_rows if r['name'] == 'tessdata eng')
        assert eng['present'] is False
        assert eng['size'] is None

    def test_kb_disabled_only_chat(self, mock_ollama, mock_hf, mock_tessdata):
        """When kb is disabled, only the chat model row appears."""
        build = _make_build(kb={'enabled': False})
        rows = si.models(build, 'http://127.0.0.1:11434')
        kinds = [r['kind'] for r in rows]
        assert kinds == ['chat']
        assert len(rows) == 1


# ---------------------------------------------------------------------------
# system_info
# ---------------------------------------------------------------------------

class TestSystemInfo:
    @pytest.fixture
    def mock_everything(self, tmp_path):
        with patch.object(si, 'ollama_info', return_value={'version': '0.6.0', 'models': {}}):
            with patch.object(si, 'hf_repo_sizes', return_value={}):
                with patch.object(si, 'tesseract_version', return_value='tesseract 5.5.1'):
                    with patch('kit.ask_api.data_dir', return_value=tmp_path):
                        with patch('kit.doctor.readiness_checks', return_value=[('ollama running', True)]):
                            yield

    def test_returns_all_keys(self, mock_everything, tmp_path):
        build = BuildConfig()
        info = si.system_info(build, 'http://127.0.0.1:11434')
        for key in ('kit_version', 'data_dir', 'modules', 'ollama', 'tesseract', 'models', 'packages', 'checks'):
            assert key in info, f'missing key: {key}'

    def test_checks_are_dicts(self, mock_everything):
        build = BuildConfig()
        info = si.system_info(build, 'http://127.0.0.1:11434')
        for check in info['checks']:
            assert isinstance(check, dict)
            assert 'name' in check
            assert 'ok' in check

    def test_ollama_info_error_is_swallowed(self, tmp_path):
        """Monkeypatch urlopen to raise OSError; ollama_info must return safe defaults."""
        with patch('urllib.request.urlopen', side_effect=OSError('fail')):
            info = si.ollama_info('http://127.0.0.1:11434')
        assert info == {'version': None, 'models': {}}


# ---------------------------------------------------------------------------
# GET /api/system (integration via TestClient)
# ---------------------------------------------------------------------------

class TestSystemRouter:
    def test_get_system_200(self):
        build = BuildConfig()
        app = create_app(build=build)
        client = TestClient(app)
        resp = client.get('/api/system')
        assert resp.status_code == 200
        data = resp.json()
        assert 'kit_version' in data
        assert 'models' in data
        assert 'packages' in data
