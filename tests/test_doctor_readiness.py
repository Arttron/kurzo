"""Tests for doctor.readiness_checks and _hf_cached."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import importlib.util

import pytest

from kit.build_config import BuildConfig
from kit.doctor import _hf_cached, readiness_checks


class _Resp:
    status = 200


# -----------------------------------------------------------------------
# _hf_cached
# -----------------------------------------------------------------------

@pytest.mark.skipif(
    importlib.util.find_spec('huggingface_hub') is None,
    reason='needs the rerank/docling extra',
)
def test_hf_cached_true(monkeypatch):
    monkeypatch.setattr(
        'huggingface_hub.try_to_load_from_cache', lambda *a, **kw: '/cached/path'
    )
    assert _hf_cached('any/repo') is True


@pytest.mark.skipif(
    importlib.util.find_spec('huggingface_hub') is None,
    reason='needs the rerank/docling extra',
)
def test_hf_cached_false(monkeypatch):
    monkeypatch.setattr(
        'huggingface_hub.try_to_load_from_cache', lambda *a, **kw: None
    )
    assert _hf_cached('any/repo') is False


# -----------------------------------------------------------------------
# readiness_checks — all pass with default BuildConfig (everything enabled)
# -----------------------------------------------------------------------

def test_readiness_all_pass_default_build(monkeypatch, tmp_path):
    build = BuildConfig(None)  # default: all features enabled
    monkeypatch.setattr('urllib.request.urlopen', lambda *a, **kw: _Resp())
    monkeypatch.setattr('kit.prefetch.ollama_has', lambda *a, **kw: True)
    monkeypatch.setattr('shutil.which', lambda *a, **kw: '/usr/bin/tesseract')

    # Pre-populate tmp_path with needed files
    (tmp_path / 'eng.traineddata').touch()
    (tmp_path / 'lit.traineddata').touch()
    (tmp_path / 'rus.traineddata').touch()
    (tmp_path / 'configs').mkdir()
    (tmp_path / 'configs' / 'tsv').touch()
    monkeypatch.setattr('kit.convert.tessdata_dir', lambda: tmp_path)
    monkeypatch.setattr('kit.doctor._hf_cached', lambda *a, **kw: True)

    checks = readiness_checks(build)
    assert all(ok for _, ok in checks)
    # Verify expected checks are present
    names = [name for name, _ in checks]
    assert 'ollama running' in names
    assert 'tesseract installed' in names
    assert 'tessdata configs' in names


# -----------------------------------------------------------------------
# readiness_checks — missing lit tessdata -> that check False
# -----------------------------------------------------------------------

def test_readiness_missing_lit_tessdata(monkeypatch, tmp_path):
    build = BuildConfig(None)
    monkeypatch.setattr('urllib.request.urlopen', lambda *a, **kw: _Resp())
    monkeypatch.setattr('kit.prefetch.ollama_has', lambda *a, **kw: True)
    monkeypatch.setattr('shutil.which', lambda *a, **kw: '/usr/bin/tesseract')

    # eng present, lit missing
    (tmp_path / 'eng.traineddata').touch()
    (tmp_path / 'rus.traineddata').touch()
    (tmp_path / 'configs').mkdir()
    (tmp_path / 'configs' / 'tsv').touch()
    monkeypatch.setattr('kit.convert.tessdata_dir', lambda: tmp_path)
    monkeypatch.setattr('kit.doctor._hf_cached', lambda *a, **kw: True)

    checks = readiness_checks(build)
    names_ok = {name: ok for name, ok in checks}
    assert names_ok.get('tessdata lit') is False
    assert names_ok.get('tessdata eng') is True


# -----------------------------------------------------------------------
# readiness_checks — Ollama down (urlopen raises OSError)
# -----------------------------------------------------------------------

def test_readiness_ollama_down(monkeypatch):
    build = BuildConfig(None)
    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda *a, **kw: (_ for _ in ()).throw(OSError('connection refused')),
    )
    monkeypatch.setattr('kit.prefetch.ollama_has', lambda *a, **kw: True)
    monkeypatch.setattr('shutil.which', lambda *a, **kw: '/usr/bin/tesseract')
    monkeypatch.setattr('kit.convert.tessdata_dir', lambda: MagicMock())
    monkeypatch.setattr('kit.doctor._hf_cached', lambda *a, **kw: True)

    checks = readiness_checks(build)
    # Must not raise — exception is caught
    assert ('ollama running', False) in checks


# -----------------------------------------------------------------------
# readiness_checks — OCR disabled build -> no tesseract/tessdata checks
# -----------------------------------------------------------------------

def test_readiness_ocr_disabled_no_tesseract_checks(monkeypatch):
    build = BuildConfig({
        "modules": {
            "kb": {
                "docling": {
                    "ocr": {
                        "enabled": False,
                    },
                },
            },
        },
    })
    monkeypatch.setattr('urllib.request.urlopen', lambda *a, **kw: _Resp())
    monkeypatch.setattr('kit.prefetch.ollama_has', lambda *a, **kw: True)

    checks = readiness_checks(build)
    names = [name for name, _ in checks]
    assert 'tesseract installed' not in names
    assert not any(n.startswith('tessdata') for n in names)
