"""Tests for kbs_api.py – KB CRUD, document endpoints, watch, and on_change callbacks."""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kit.build_config import BuildConfig
from kit.kbs import KbRegistry
from kit.kbs_api import create_kbs_router


# ── Fake helpers ─────────────────────────────────────────────────────────


class FakeIndex:
    """Stand-in for SearchIndex that never touches disk."""

    def index_markdown(self, name, md, chunk_max):
        return 1

    def remove_doc(self, name):
        return 1


class FakeWatcher:
    """Stand-in for a file watcher."""

    def __init__(self):
        self.scanned = False
        self.enabled = True

    def status(self):
        return {'watching': True, 'pending': 0}

    def scan(self):
        self.scanned = True
        return {'scanned': True}


# ── Fixtures ─────────────────────────────────────────────────────────────


@pytest.fixture
def app(tmp_path):
    build = BuildConfig()
    root = tmp_path / 'kbs'
    registry = KbRegistry(build, root=root)
    registry.ensure_defaults()

    # Monkeypatch registry.index to return FakeIndex
    original_index = registry.index

    def fake_index(kb_id):
        # Still need the KB to exist
        original_index(kb_id)
        return FakeIndex()

    registry.index = fake_index

    on_change_log = []

    def on_change(kb_id, event):
        on_change_log.append((kb_id, event))

    watcher = FakeWatcher()

    router = create_kbs_router(
        get_registry=lambda: registry,
        build=build,
        get_watcher=lambda kb_id: watcher,
        on_change=on_change,
    )

    fastapi_app = FastAPI()
    fastapi_app.include_router(router)
    return TestClient(fastapi_app), on_change_log


# ── Tests ────────────────────────────────────────────────────────────────


class TestListKbs:
    def test_list_contains_main_and_reconcile(self, app):
        client, _ = app
        resp = client.get('/api/kbs')
        assert resp.status_code == 200
        ids = [kb['id'] for kb in resp.json()['kbs']]
        assert 'main' in ids
        assert 'reconcile' in ids


class TestCreateKb:
    def test_create_sutartys(self, app):
        client, log = app
        resp = client.post('/api/kbs', json={'name': 'Sutartys', 'top_k': 8})
        assert resp.status_code == 201
        body = resp.json()
        assert body['id'] == 'sutartys'
        assert body['name'] == 'Sutartys'
        assert body['top_k'] == 8

    def test_create_without_name_returns_400(self, app):
        client, _ = app
        resp = client.post('/api/kbs', json={'top_k': 5})
        assert resp.status_code == 400

    def test_create_top_k_99_returns_400(self, app):
        client, _ = app
        resp = client.post('/api/kbs', json={'name': 'Bad', 'top_k': 99})
        assert resp.status_code == 400

    def test_on_change_created(self, app):
        client, log = app
        client.post('/api/kbs', json={'name': 'Sutartys', 'top_k': 8})
        assert ('sutartys', 'created') in log


class TestGetKb:
    def test_get_existing(self, app):
        client, _ = app
        resp = client.get('/api/kbs/main')
        assert resp.status_code == 200
        assert resp.json()['id'] == 'main'

    def test_get_unknown_returns_404(self, app):
        client, _ = app
        resp = client.get('/api/kbs/unknown')
        assert resp.status_code == 404


class TestPatchKb:
    def test_patch_name(self, app):
        client, _ = app
        resp = client.patch('/api/kbs/main', json={'name': 'Pagalba'})
        assert resp.status_code == 200
        assert resp.json()['name'] == 'Pagalba'

    def test_patch_unknown_returns_404(self, app):
        client, _ = app
        resp = client.patch('/api/kbs/nonexistent', json={'name': 'X'})
        assert resp.status_code == 404


class TestDeleteKb:
    def test_delete_reconcile_returns_409(self, app):
        client, _ = app
        resp = client.delete('/api/kbs/reconcile')
        assert resp.status_code == 409

    def test_delete_created_then_404(self, app):
        client, log = app
        client.post('/api/kbs', json={'name': 'Sutartys'})
        resp = client.delete('/api/kbs/sutartys')
        assert resp.status_code == 200
        assert resp.json() == {'id': 'sutartys', 'deleted': True}
        # Verify it is gone
        resp2 = client.get('/api/kbs/sutartys')
        assert resp2.status_code == 404

    def test_on_change_deleted(self, app):
        client, log = app
        client.post('/api/kbs', json={'name': 'Sutartys'})
        log.clear()
        client.delete('/api/kbs/sutartys')
        assert ('sutartys', 'deleted') in log


class TestDocs:
    def test_docs_list_unknown_kb_returns_404(self, app):
        client, _ = app
        resp = client.get('/api/kbs/unknown/docs')
        assert resp.status_code == 404

    def test_docs_list_main(self, app):
        client, _ = app
        resp = client.get('/api/kbs/main/docs')
        assert resp.status_code == 200
        assert 'documents' in resp.json()

    def test_upload_md_file(self, app, tmp_path):
        client, _ = app
        test_file = tmp_path / 'test_doc.md'
        test_file.write_text('# Test document\n\nSome content here.')
        with open(test_file, 'rb') as f:
            resp = client.post(
                '/api/kbs/main/docs',
                files=[('files', ('test_doc.md', f, 'text/markdown'))],
            )
        assert resp.status_code == 200
        docs = resp.json()['documents']
        assert len(docs) == 1
        assert docs[0]['name'] == 'test_doc.md'
        assert docs[0]['error'] is None

    def test_get_doc_unknown_kb_returns_404(self, app):
        client, _ = app
        resp = client.get('/api/kbs/unknown/docs/some.md')
        assert resp.status_code == 404

    def test_delete_doc_unknown_kb_returns_404(self, app):
        client, _ = app
        resp = client.delete('/api/kbs/unknown/docs/some.md')
        assert resp.status_code == 404


class TestWatch:
    def test_watch_status(self, app):
        client, _ = app
        resp = client.get('/api/kbs/main/watch')
        assert resp.status_code == 200
        body = resp.json()
        assert 'enabled' in body
        assert 'watching' in body

    def test_watch_unknown_kb_returns_404(self, app):
        client, _ = app
        resp = client.get('/api/kbs/unknown/watch')
        assert resp.status_code == 404

    def test_watch_scan(self, app):
        client, _ = app
        resp = client.post('/api/kbs/main/watch/scan')
        assert resp.status_code == 200

    def test_watch_scan_unknown_kb_returns_404(self, app):
        client, _ = app
        resp = client.post('/api/kbs/unknown/watch/scan')
        assert resp.status_code == 404
