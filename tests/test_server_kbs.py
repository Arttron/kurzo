from pathlib import Path

from fastapi.testclient import TestClient

import kit.server as server
from kit.build_config import BuildConfig


def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(server, 'make_scorer', lambda build=None: None)
    return TestClient(server.create_app(build=BuildConfig()))


def test_get_kbs_returns_default_ids(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    resp = client.get('/api/kbs')
    assert resp.status_code == 200
    data = resp.json()
    ids = [kb['id'] for kb in data['kbs']]
    assert 'main' in ids
    assert 'reconcile' in ids


def test_legacy_migration(tmp_path, monkeypatch):
    # Create legacy kb structure
    md_dir = tmp_path / 'kb' / 'md'
    md_dir.mkdir(parents=True)
    (md_dir / 'a.md').write_text('# A')
    originals_dir = tmp_path / 'kb' / 'originals'
    originals_dir.mkdir(parents=True)
    (originals_dir / 'a.md').write_text('# A')

    client = make_client(tmp_path, monkeypatch)
    resp = client.get('/api/kbs')
    assert resp.status_code == 200

    # Verify file was migrated to new location
    migrated = tmp_path / 'kbs' / 'main' / 'md' / 'a.md'
    assert migrated.exists()


def test_create_and_delete_kb(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)

    # Create
    resp = client.post('/api/kbs', json={'name': 'Sutartys'})
    assert resp.status_code == 201
    assert resp.json()['id'] == 'sutartys'

    # Delete
    resp = client.delete('/api/kbs/sutartys')
    assert resp.status_code == 200

    # Gone
    resp = client.get('/api/kbs/sutartys')
    assert resp.status_code == 404


def test_delete_protected_kb(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    resp = client.delete('/api/kbs/reconcile')
    assert resp.status_code == 409
