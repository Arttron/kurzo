import kit.convert
"""Tests for kit.prefetch — no network, no Ollama, no docling."""

import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from kit.build_config import BuildConfig
from kit import prefetch


# ── helpers ──────────────────────────────────────────────────────────────

def _json_bytes(obj):
    """Return bytes of a JSON-encoded object."""
    return json.dumps(obj).encode()


class FakeResponse:
    """urllib.request.urlopen return value that reads from bytes."""

    def __init__(self, body: bytes):
        self._body = body
        self._pos = 0

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def __iter__(self):
        for line in self._body.split(b"\n"):
            if line:
                yield line


class FakeResponseIter(FakeResponse):
    """Same but __iter__ yields lines (for streaming pulls)."""
    pass


# ── ollama_models ────────────────────────────────────────────────────────

def test_ollama_models_defaults():
    cfg = BuildConfig()
    models = prefetch.ollama_models(cfg)
    assert "qwen3:14b" in models
    assert "bge-m3" in models


def test_ollama_models_chat_disabled():
    cfg = BuildConfig({"modules": {"chat": {"enabled": False}}})
    models = prefetch.ollama_models(cfg)
    assert "qwen3:14b" not in models
    assert "bge-m3" in models


def test_ollama_models_kb_disabled():
    cfg = BuildConfig({"modules": {"kb": {"enabled": False}}})
    models = prefetch.ollama_models(cfg)
    assert "bge-m3" not in models
    assert "qwen3:14b" in models


def test_ollama_models_no_duplicates():
    cfg = BuildConfig({"modules": {"chat": {"model": "bge-m3"}}})
    models = prefetch.ollama_models(cfg)
    assert models.count("bge-m3") == 1


# ── ollama_has ──────────────────────────────────────────────────────────

def test_ollama_has_exact():
    body = _json_bytes({"models": [{"name": "bge-m3"}]})
    with patch("urllib.request.urlopen", return_value=FakeResponse(body)):
        assert prefetch.ollama_has("bge-m3", "http://localhost:11434") is True


def test_ollama_has_latest_suffix():
    body = _json_bytes({"models": [{"name": "bge-m3:latest"}]})
    with patch("urllib.request.urlopen", return_value=FakeResponse(body)):
        assert prefetch.ollama_has("bge-m3", "http://localhost:11434") is True


def test_ollama_has_missing():
    body = _json_bytes({"models": []})
    with patch("urllib.request.urlopen", return_value=FakeResponse(body)):
        assert prefetch.ollama_has("bge-m3", "http://localhost:11434") is False


def test_ollama_has_unreachable():
    with patch("urllib.request.urlopen", side_effect=OSError("nope")):
        assert prefetch.ollama_has("bge-m3", "http://localhost:11434") is False


# ── pull_ollama ─────────────────────────────────────────────────────────

def test_pull_ollama_success():
    lines = b'{"status":"downloading","completed":10,"total":100}\n{"status":"success","completed":100,"total":100}\n'
    progress_calls: list[tuple] = []

    def on_progress(*args):
        progress_calls.append(args)

    with patch("urllib.request.urlopen", return_value=FakeResponseIter(lines)):
        prefetch.pull_ollama("bge-m3", "http://localhost:11434", on_progress=on_progress)

    statuses = [c[0] for c in progress_calls]
    assert "downloading" in statuses
    assert "success" in statuses


def test_pull_ollama_error():
    lines = b'{"error":"not found"}\n'
    with patch("urllib.request.urlopen", return_value=FakeResponseIter(lines)):
        with pytest.raises(prefetch.PrefetchError, match="not found"):
            prefetch.pull_ollama("bge-m3", "http://localhost:11434")


# ── prefetch_tessdata ───────────────────────────────────────────────────

def test_prefetch_tessdata_downloads(tmp_path, monkeypatch):
    monkeypatch.setattr(prefetch, "system_tessdata", lambda: None)

    downloaded_paths: list[Path] = []

    def fake_download(url, dest):
        dest.write_bytes(b"x")
        downloaded_paths.append(dest)

    langs = prefetch.prefetch_tessdata(
        ["eng", "rus"], tmp_path, variant="fast", download=fake_download
    )

    # eng, rus, osd should be downloaded
    assert set(langs) == {"eng", "rus", "osd"}
    assert (tmp_path / "eng.traineddata").exists()
    assert (tmp_path / "rus.traineddata").exists()
    assert (tmp_path / "osd.traineddata").exists()
    # TSV config written
    assert (tmp_path / "configs" / "tsv").exists()
    assert (tmp_path / "configs" / "tsv").read_text() == prefetch.TSV_CONFIG


def test_prefetch_tessdata_existing_not_redownloaded(tmp_path, monkeypatch):
    monkeypatch.setattr(prefetch, "system_tessdata", lambda: None)

    # Pre-create eng file
    (tmp_path / "eng.traineddata").write_bytes(b"already")

    downloaded_paths: list[Path] = []

    def fake_download(url, dest):
        dest.write_bytes(b"x")
        downloaded_paths.append(dest)

    langs = prefetch.prefetch_tessdata(
        ["eng"], tmp_path, variant="fast", download=fake_download
    )

    # eng should NOT be re-downloaded (only osd)
    assert "eng" not in langs
    assert "osd" in langs


# ── run_prefetch ────────────────────────────────────────────────────────

def test_run_prefetch_one_step_fails_others_continue(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")

    cfg = BuildConfig({
        "modules": {
            "chat": {"enabled": False},
            "kb": {
                "enabled": True,
                "docling": {
                    "enabled": True,
                    "ocr": {"enabled": True},
                },
                "rerank": {"enabled": True},
            },
        }
    })

    # ollama_has returns False so pull is attempted
    monkeypatch.setattr(prefetch, "ollama_has", lambda m, u: False)

    def fake_pull(model, url, on_progress=None):
        if model == "bge-m3":
            raise OSError("network error")

    monkeypatch.setattr(prefetch, "pull_ollama", fake_pull)
    monkeypatch.setattr(prefetch, "prefetch_tessdata", lambda *a, **k: [])
    monkeypatch.setattr(prefetch, "prefetch_reranker", lambda m: None)
    monkeypatch.setattr(prefetch, "prefetch_docling", lambda b: None)

    monkeypatch.setattr(kit.convert, "tessdata_dir", lambda: tmp_path)

    results = prefetch.run_prefetch(cfg)

    # HF_HUB_OFFLINE should be removed
    assert "HF_HUB_OFFLINE" not in os.environ

    # We expect: ollama bge-m3 (fail), tessdata (ok), reranker (ok), docling (ok)
    names = [r[0] for r in results]
    assert "ollama bge-m3" in names
    assert "tessdata" in names
    assert any(n.startswith("reranker") for n in names)
    assert "docling models" in names

    # bge-m3 failed, rest succeeded
    bge = [r for r in results if r[0] == "ollama bge-m3"][0]
    assert bge[1] is False
    tess = [r for r in results if r[0] == "tessdata"][0]
    assert tess[1] is True
    rerank = [r for r in results if r[0].startswith("reranker")][0]
    assert rerank[1] is True
    docling = [r for r in results if r[0] == "docling models"][0]
    assert docling[1] is True


def test_run_prefetch_all_ok_logs_pull_progress(monkeypatch, tmp_path):
    cfg = BuildConfig({"modules": {"chat": {"enabled": False}}})

    monkeypatch.setattr(prefetch, "ollama_has", lambda m, u: False)

    def fake_pull(model, url, on_progress=None):
        on_progress("pulling manifest", None, None)
        for done in (0, 5, 50, 100):
            on_progress("pulling abc", done, 100)
        on_progress("success", None, None)

    monkeypatch.setattr(prefetch, "pull_ollama", fake_pull)
    monkeypatch.setattr(prefetch, "prefetch_tessdata", lambda *a, **k: ["lit", "osd"])
    monkeypatch.setattr(prefetch, "prefetch_reranker", lambda m: None)
    monkeypatch.setattr(prefetch, "prefetch_docling", lambda b: None)
    monkeypatch.setattr(kit.convert, "tessdata_dir", lambda: tmp_path)

    lines = []
    results = prefetch.run_prefetch(cfg, url="http://x", log=lines.append)

    assert all(ok for _, ok, _ in results), results
    assert dict((n, d) for n, _, d in results)["tessdata"] == "downloaded: lit, osd"
    assert "    pulling abc 0%" in lines and "    pulling abc 50%" in lines
    assert "    pulling abc 5%" not in lines  # progress is logged in 10% steps
