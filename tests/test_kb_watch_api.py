"""Tests for the KB watcher API routes (no network)."""

import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import kit.chat
from kit.build_config import BuildConfig
from kit.embed import EmbeddingError
from kit.kb_store import KbStore
from kit.search import SearchIndex
from kit.server import create_app
from kit.store import Store


def _fake_stream_answer(question, excerpts):
    yield 'OK'


@pytest.fixture(autouse=True)
def _monkeypatch_stream_answer(monkeypatch):
    monkeypatch.setattr(kit.chat, 'stream_answer', _fake_stream_answer)


def _make_build(watched_dir, watch_enabled=True):
    config = {
        'modules': {
            'kb': {
                'enabled': True,
                'docling': {'enabled': False},
                'watch': {
                    'paths': [str(watched_dir)],
                    'interval_s': 1,
                },
            },
        },
    }
    if not watch_enabled:
        config['modules']['kb']['watch']['enabled'] = False
    return BuildConfig(config)


def _make_app(tmp_path, watched_dir, watch_enabled=True, watch_on_start=False):
    build = _make_build(watched_dir, watch_enabled=watch_enabled)

    def bad_embed(texts):
        raise EmbeddingError('no service')

    idx = SearchIndex(Store(':memory:'), embedder=bad_embed)
    kb = KbStore(tmp_path / 'kb')
    return create_app(index=idx, kb=kb, build=build, watch_on_start=watch_on_start)


# -- tests --------------------------------------------------------------------

class TestWatchStatus:
    def test_watch_status_enabled_and_not_running(self, tmp_path):
        watched_dir = tmp_path / 'watched'
        watched_dir.mkdir()
        app = _make_app(tmp_path, watched_dir)
        with TestClient(app) as client:
            resp = client.get('/api/kb/watch')
            assert resp.status_code == 200
            data = resp.json()
            assert data['enabled'] is True
            assert data['paths'] == [str(watched_dir)]
            assert data['running'] is False

    def test_watch_disabled_route_not_registered(self, tmp_path):
        watched_dir = tmp_path / 'watched'
        watched_dir.mkdir()
        app = _make_app(tmp_path, watched_dir, watch_enabled=False)
        with TestClient(app) as client:
            resp = client.get('/api/kb/watch')
            assert resp.status_code == 404


class TestWatchScan:
    def test_scan_adds_file(self, tmp_path):
        watched_dir = tmp_path / 'watched'
        watched_dir.mkdir()
        app = _make_app(tmp_path, watched_dir)
        with TestClient(app) as client:
            # Put a notes.md into the watched directory
            (watched_dir / 'notes.md').write_text('# Hello\n\nWorld\n')
            resp = client.post('/api/kb/watch/scan')
            assert resp.status_code == 200
            data = resp.json()
            assert 'notes.md' in data['added']

            # GET /api/kb/docs should list it
            docs_resp = client.get('/api/kb/docs')
            assert docs_resp.status_code == 200
            names = [d['name'] for d in docs_resp.json()['documents']]
            assert 'notes.md' in names


class TestWatchOnStart:
    def test_watcher_starts_on_startup(self, tmp_path):
        watched_dir = tmp_path / 'watched'
        watched_dir.mkdir()
        app = _make_app(tmp_path, watched_dir, watch_on_start=True)

        with TestClient(app) as client:
            resp = client.get('/api/kb/watch')
            assert resp.status_code == 200
            assert resp.json()['running'] is True

        # After the context exits, lifespan shutdown stops the watcher
        assert app.state.watcher is not None
        assert app.state.watcher.status()['running'] is False
