"""Tests for scripts/build_kit.py — never touches the real build.json."""

import importlib.util
import json
from pathlib import Path

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "build_kit.py"


def _load_script():
    """Load build_kit.py from the real repo."""
    spec = importlib.util.spec_from_file_location("build_kit", _SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestBuildKit:
    def test_reconcile_profile(self, tmp_path, monkeypatch):
        """Build with 'reconcile' profile writes correct build.json."""
        (tmp_path / "src" / "kit").mkdir(parents=True)
        profiles = tmp_path / "profiles"
        profiles.mkdir()
        (profiles / "reconcile.json").write_text(
            json.dumps({
                "modules": {"kb": {"enabled": False}},
                "languages": ["lt", "en", "ru"],
                "default_language": "lt",
            })
        )
        script_mod = _load_script()
        monkeypatch.setattr(script_mod, 'ROOT', tmp_path)
        ret = script_mod.main(["reconcile", "--skip-ui"])
        assert ret == 0

        data = json.loads((tmp_path / "src" / "kit" / "build.json").read_text())
        assert data["modules"]["kb"]["enabled"] is False

    def test_missing_profile_returns_2(self, tmp_path, monkeypatch):
        """A non-existent profile name exits with code 2."""
        (tmp_path / "src" / "kit").mkdir(parents=True)
        (tmp_path / "profiles").mkdir()
        script_mod = _load_script()
        monkeypatch.setattr(script_mod, 'ROOT', tmp_path)
        ret = script_mod.main(["missing", "--skip-ui"])
        assert ret == 2

    def test_invalid_profile_returns_2(self, tmp_path, monkeypatch):
        """A profile with kb.top_k=0 is invalid (code 2)."""
        (tmp_path / "src" / "kit").mkdir(parents=True)
        profiles = tmp_path / "profiles"
        profiles.mkdir()
        (profiles / "bad.json").write_text(
            json.dumps({
                "modules": {"kb": {"top_k": 0}},
                "languages": ["lt"],
                "default_language": "lt",
            })
        )
        script_mod = _load_script()
        monkeypatch.setattr(script_mod, 'ROOT', tmp_path)
        ret = script_mod.main(["bad", "--skip-ui"])
        assert ret == 2
