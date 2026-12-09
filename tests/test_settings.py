"""Settings overrides, validation, and API surface."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kit.build_config import BuildConfig
from kit.settings import (
    EDITABLE,
    SettingsService,
    apply,
    available,
    load_overrides,
    save_overrides,
    settings_path,
    validate,
    values,
)
from kit.settings_api import create_settings_router


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    d = tmp_path / 'data'
    d.mkdir()
    monkeypatch.setenv('KIT_DATA_DIR', str(d))
    # Re-import so data_dir() picks up the new env
    import importlib
    import kit.ask_api
    importlib.reload(kit.ask_api)
    return d


@pytest.fixture(autouse=True)
def _reimport_settings(data_dir):
    """Force settings module to reload so it sees the new data_dir()."""
    import importlib
    import kit.settings
    importlib.reload(kit.settings)
    yield


class TestPatchAndPersist:
    def test_patch_history_turns_persists(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        result = svc.patch({'chat.history_turns': 3})
        assert build.get('chat.history_turns') == 3
        assert result['values']['chat.history_turns'] == 3
        # File on disk
        raw = json.loads(settings_path().read_text())
        assert raw == {'chat.history_turns': 3}
        # Fresh BuildConfig + service reloads the override
        import importlib
        import kit.settings
        importlib.reload(kit.settings)
        build2 = BuildConfig()
        svc2 = kit.settings.SettingsService(build2)
        assert build2.get('chat.history_turns') == 3


class TestValidation:
    def test_unknown_key_rejected(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='not editable'):
            svc.patch({'unknown.key': 1})

    def test_kb_enabled_rejected(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='not editable'):
            svc.patch({'kb.enabled': False})
        # Build unchanged
        assert build.enabled('kb') is True

    def test_bad_ocr_langs(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='unknown OCR lang'):
            svc.patch({'kb.docling.ocr.langs': ['lit', 'xx']})

    def test_history_turns_out_of_range(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='must be 0..50'):
            svc.patch({'chat.history_turns': 99})

    def test_watch_paths_relative_rejected(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='not editable'):
            svc.patch({'kb.watch.paths': ['/abs']})

    def test_watch_paths_tilde_expanded(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='not editable'):
            svc.patch({'kb.watch.paths': ['~/Docs']})

    def test_kb_ids_valid(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        svc.patch({'channels.telegram.kb_ids': ['main', 'x']})
        assert build.get('channels.telegram.kb_ids') == ['main', 'x']

    def test_kb_ids_invalid(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='must be a list of KB ids'):
            svc.patch({'channels.telegram.kb_ids': 'x'})


class TestChannelToggle:
    def test_toggle_telegram(self, data_dir):
        build = BuildConfig()
        assert build.enabled('channels.telegram') is False
        svc = SettingsService(build)
        svc.patch({'channels.telegram.enabled': True})
        assert build.enabled('channels.telegram') is True

    def test_reset_telegram(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        svc.patch({'channels.telegram.enabled': True})
        svc.reset(['channels.telegram.enabled'])
        assert build.enabled('channels.telegram') is False


class TestModuleDisabled:
    def test_kb_disabled_hides_kb_settings(self, data_dir):
        build = BuildConfig({'modules': {'kb': {'enabled': False}}})
        svc = SettingsService(build)
        vals = values(build)
        kb_keys = [k for k in vals if k.startswith('kb.')]
        assert kb_keys == []

    def test_kb_disabled_blocks_patch(self, data_dir):
        build = BuildConfig({'modules': {'kb': {'enabled': False}}})
        svc = SettingsService(build)
        with pytest.raises(ValueError, match='not editable'):
            svc.patch({'kb.top_k': 10})


class TestOnChange:
    def test_on_change_called(self, data_dir):
        collected = []
        build = BuildConfig()
        svc = SettingsService(build, on_change=collected.append)
        svc.patch({'chat.history_turns': 5})
        assert collected == [{'chat.history_turns'}]


class TestAPI:
    @pytest.fixture
    def client(self, data_dir):
        build = BuildConfig()
        svc = SettingsService(build)
        app = FastAPI()
        app.include_router(create_settings_router(lambda: svc))
        return TestClient(app)

    def test_get_200(self, client):
        resp = client.get('/api/settings')
        assert resp.status_code == 200
        body = resp.json()
        assert 'values' in body

    def test_patch_bad_400(self, client):
        resp = client.patch('/api/settings', json={'chat.history_turns': 99})
        assert resp.status_code == 400

    def test_patch_good_200(self, client):
        resp = client.patch('/api/settings', json={'chat.history_turns': 3})
        assert resp.status_code == 200
        assert resp.json()['values']['chat.history_turns'] == 3

    def test_reset_200(self, client):
        client.patch('/api/settings', json={'chat.history_turns': 3})
        resp = client.post('/api/settings/reset', json={'keys': ['chat.history_turns']})
        assert resp.status_code == 200
