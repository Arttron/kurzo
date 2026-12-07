import json
import os
from pathlib import Path

import pytest

from kit.build_config import (
    DEFAULTS,
    BuildConfig,
    load_build_config,
    parse_build_config,
)


# ── packaged file ────────────────────────────────────────────────────────

def test_packaged_file_equals_defaults():
    pkg = Path(__file__).resolve().parent.parent / "src" / "kit" / "build.json"
    with open(pkg, encoding="utf-8") as f:
        data = json.load(f)
    cfg = BuildConfig()
    assert cfg.to_dict() == data


# ── enabled() on defaults ────────────────────────────────────────────────

def test_enabled_kb_rerank_true():
    assert BuildConfig().enabled("kb.rerank") is True


def test_enabled_modules_default_order():
    expected = [
        "chat",
        "kb",
        "kb.docling",
        "kb.docling.ocr",
        "kb.rerank",
        "kb.watch",
        "reconcile",
        "channels",
        "channels.telegram",
    ]
    assert BuildConfig().enabled_modules() == expected


# ── disabling kb cascades ───────────────────────────────────────────────

def test_disable_kb_cascades():
    cfg = BuildConfig({"modules": {"kb": {"enabled": False}}})
    assert cfg.enabled("kb.rerank") is False
    assert cfg.enabled("kb.docling.ocr") is False
    assert cfg.enabled("kb.watch") is False
    assert cfg.get("kb.rerank.enabled") is True


# ── enabled() KeyError ──────────────────────────────────────────────────

def test_enabled_unknown_key():
    with pytest.raises(KeyError):
        BuildConfig().enabled("nope")


# ── unknown key at any level raises ValueError ──────────────────────────

def test_unknown_top_level_key():
    with pytest.raises(ValueError):
        BuildConfig({"foo": 1})


def test_unknown_module_key():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"foo": {"enabled": True}}})


def test_unknown_nested_key():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"rerank": {"foo": 1}}}})


# ── wrong types ─────────────────────────────────────────────────────────

def test_enabled_wrong_type():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"chat": {"enabled": "yes"}}})


def test_top_k_float():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"top_k": 1.5}}})


def test_top_k_bool():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"top_k": True}}})


# ── int accepted for float field ────────────────────────────────────────

def test_vat_rate_int_to_float():
    cfg = BuildConfig({"modules": {"reconcile": {"vat_rate": 0}}})
    assert cfg.get("reconcile.vat_rate") == 0.0


# ── extras() ────────────────────────────────────────────────────────────

def test_extras_defaults():
    assert BuildConfig().extras() == ["docling", "rerank"]


def test_extras_empty_when_kb_disabled():
    cfg = BuildConfig({"modules": {"kb": {"enabled": False}}})
    assert cfg.extras() == []


# ── enabled_modules with channels disabled ──────────────────────────────

def test_enabled_modules_channels_disabled():
    cfg = BuildConfig({"modules": {"channels": {"enabled": False}}})
    mods = cfg.enabled_modules()
    for m in mods:
        assert not m.startswith("channels")


# ── validation errors ──────────────────────────────────────────────────

def test_bad_language():
    with pytest.raises(ValueError):
        BuildConfig({"languages": ["xx"]})


def test_duplicate_language():
    with pytest.raises(ValueError):
        BuildConfig({"languages": ["lt", "lt"]})


def test_empty_languages():
    with pytest.raises(ValueError):
        BuildConfig({"languages": []})


def test_default_language_outside_languages():
    with pytest.raises(ValueError):
        BuildConfig({"languages": ["en"], "default_language": "lt"})


def test_bad_format():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"formats": ["exe"]}}})


def test_bad_ocr_engine():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"docling": {"ocr": {"engine": "bad"}}}}})


def test_bad_tessdata():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"docling": {"ocr": {"tessdata": "huge"}}}}})


def test_min_confidence_too_high():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"docling": {"ocr": {"min_confidence": 2}}}}})


def test_chunk_max_chars_too_small():
    with pytest.raises(ValueError):
        BuildConfig({"modules": {"kb": {"chunk_max_chars": 10}}})


def test_allowed_chat_ids_bad_type():
    with pytest.raises(ValueError):
        BuildConfig(
            {
                "modules": {
                    "channels": {"telegram": {"allowed_chat_ids": ["x"]}}
                }
            }
        )


def test_kb_default_requires_kb():
    with pytest.raises(ValueError):
        BuildConfig(
            {
                "modules": {
                    "kb": {"enabled": False},
                    "chat": {"kb_default": True},
                }
            }
        )


# ── load_build_config ──────────────────────────────────────────────────

def test_load_build_config_from_tmp(tmp_path):
    p = tmp_path / "test.json"
    p.write_text(json.dumps(DEFAULTS), encoding="utf-8")
    cfg = load_build_config(str(p))
    assert isinstance(cfg, BuildConfig)


def test_load_build_config_env(monkeypatch):
    p = Path(__file__).resolve().parent.parent / "src" / "kit" / "build.json"
    monkeypatch.setenv("KIT_BUILD_CONFIG", str(p))
    cfg = load_build_config()
    assert isinstance(cfg, BuildConfig)


# ── to_dict round-trips ────────────────────────────────────────────────

def test_to_dict_round_trip():
    cfg = BuildConfig()
    data = cfg.to_dict()
    cfg2 = BuildConfig(data)
    assert cfg2.to_dict() == data
