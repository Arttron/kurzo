"""Tests for src/kit/build_config."""

import json
import os
from pathlib import Path

import pytest
from kit.build_config import (
    BuildConfig,
    load_build_config,
    parse_build_config,
)


def test_default_json_loads():
    """The packaged build.json loads with all modules enabled and expected languages."""
    cfg = load_build_config()
    assert cfg.modules == {"reconcile": True, "search": True, "rerank": True}
    assert cfg.languages == ("lt", "en", "ru")
    assert cfg.default_language == "lt"


def test_parse_empty_dict():
    """parse_build_config({}) enables everything."""
    cfg = parse_build_config({})
    assert cfg.modules == {"reconcile": True, "search": True, "rerank": True}
    assert cfg.languages == ("lt", "en", "ru")
    assert cfg.default_language == "lt"


def test_unknown_module_raises():
    """An unknown module key raises ValueError."""
    with pytest.raises(ValueError, match="unknown module"):
        parse_build_config({"modules": {"unknown_module": True}})


def test_non_bool_value_raises():
    """A non-bool module value raises ValueError."""
    with pytest.raises(ValueError, match="must be bool"):
        parse_build_config({"modules": {"reconcile": 1}})


def test_rerank_true_search_false_raises():
    """{'modules': {'search': False}} with rerank defaulting True raises ValueError."""
    with pytest.raises(ValueError, match="rerank requires search"):
        parse_build_config({"modules": {"search": False}})


def test_search_false_rerank_false():
    """{'modules': {'search': False, 'rerank': False}} gives reconcile True, search False."""
    cfg = parse_build_config({"modules": {"search": False, "rerank": False}})
    assert cfg.modules["reconcile"] is True
    assert cfg.modules["search"] is False
    assert cfg.modules["rerank"] is False


def test_bad_language_raises():
    """A language not in KNOWN_LANGUAGES raises ValueError."""
    with pytest.raises(ValueError, match="unknown language"):
        parse_build_config({"languages": ["de"]})


def test_duplicate_languages_raises():
    """Duplicate languages in the list raise ValueError."""
    with pytest.raises(ValueError, match="duplicate"):
        parse_build_config({"languages": ["lt", "lt"]})


def test_empty_languages_raises():
    """An empty languages list raises ValueError."""
    with pytest.raises(ValueError, match="non-empty"):
        parse_build_config({"languages": []})


def test_default_language_not_in_languages_raises():
    """default_language not in the languages list raises ValueError."""
    with pytest.raises(ValueError):
        parse_build_config({"languages": ["en"], "default_language": "lt"})


def test_load_build_config_from_tmp_path(tmp_path: Path):
    """load_build_config(tmp_path file) works."""
    file = tmp_path / "build.json"
    file.write_text(
        json.dumps({"modules": {"reconcile": True}, "languages": ["en"]}),
        encoding="utf-8",
    )
    cfg = load_build_config(file)
    assert cfg.modules["reconcile"] is True
    assert cfg.languages == ("en",)


def test_kit_build_config_env(monkeypatch, tmp_path: Path):
    """KIT_BUILD_CONFIG env pointing to a tmp file is honoured."""
    file = tmp_path / "env_build.json"
    file.write_text(
        json.dumps({"modules": {"search": False, "rerank": False}, "languages": ["ru"]}),
        encoding="utf-8",
    )
    monkeypatch.setenv("KIT_BUILD_CONFIG", str(file))
    cfg = load_build_config()
    assert cfg.modules["search"] is False
    assert cfg.modules["rerank"] is False
    assert cfg.languages == ("ru",)


def test_to_dict_round_trips():
    """to_dict round-trips through parse_build_config."""
    original = parse_build_config({"modules": {"reconcile": True, "search": False, "rerank": False}, "languages": ["lt", "ru"], "default_language": "ru"})
    cfg = parse_build_config(original.to_dict())
    assert cfg.modules == original.modules
    assert cfg.languages == original.languages
    assert cfg.default_language == original.default_language
