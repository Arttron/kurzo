"""Tests for kb_api router (no network)."""

import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import kit.chat
from kit.ask_api import create_router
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


def _build_no_docling():
    return BuildConfig({'modules': {'kb': {'docling': {'enabled': False}}}})


@pytest.fixture()
def app(tmp_path):
    def bad_embed(texts):
        raise EmbeddingError('no service')

    build = _build_no_docling()
    idx = SearchIndex(Store(':memory:'), embedder=bad_embed)
    kb = KbStore(tmp_path / 'kb')
    return create_app(index=idx, kb=kb, build=build)


@pytest.fixture()
def client(app):
    return TestClient(app)


# -- tests --------------------------------------------------------------------

class TestUpload:
    def test_upload_csv_has_chunks(self, client, tmp_path):
        csv_path = tmp_path / 'prices.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['Preke', 'Kaina'])
            w.writerow(['Varztai', '1.50'])
        with csv_path.open('rb') as f:
            resp = client.post('/api/kb/docs', files=[('files', ('prices.csv', f, 'text/csv'))])
        assert resp.status_code == 200
        docs = resp.json()['documents']
        assert len(docs) == 1
        assert docs[0]['name'] == 'prices.csv'
        assert docs[0]['chunks'] > 0
        assert docs[0]['error'] is None

    def test_upload_exe_error(self, client, tmp_path):
        exe_path = tmp_path / 'bad.exe'
        exe_path.write_bytes(b'\x00')
        with exe_path.open('rb') as f:
            resp = client.post('/api/kb/docs', files=[('files', ('bad.exe', f, 'application/octet-stream'))])
        assert resp.status_code == 200
        docs = resp.json()['documents']
        assert docs[0]['name'] == 'bad.exe'
        assert docs[0]['chunks'] == 0
        assert docs[0]['error'] is not None

    def test_api_index_alias(self, client, tmp_path):
        csv_path = tmp_path / 'items.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['A', 'B'])
            w.writerow(['1', '2'])
        with csv_path.open('rb') as f:
            resp = client.post('/api/index', files=[('files', ('items.csv', f, 'text/csv'))])
        assert resp.status_code == 200
        docs = resp.json()['documents']
        assert len(docs) == 1
        assert docs[0]['name'] == 'items.csv'
        assert docs[0]['chunks'] > 0


class TestList:
    def test_list_contains_uploaded(self, client, tmp_path):
        csv_path = tmp_path / 'prices.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['Preke', 'Kaina'])
            w.writerow(['Varztai', '1.50'])
        with csv_path.open('rb') as f:
            client.post('/api/kb/docs', files=[('files', ('prices.csv', f, 'text/csv'))])
        resp = client.get('/api/kb/docs')
        assert resp.status_code == 200
        names = [d['name'] for d in resp.json()['documents']]
        assert 'prices.csv' in names


class TestGet:
    def test_get_returns_markdown_with_pipe(self, client, tmp_path):
        csv_path = tmp_path / 'prices.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['Preke', 'Kaina'])
            w.writerow(['Varztai', '1.50'])
        with csv_path.open('rb') as f:
            client.post('/api/kb/docs', files=[('files', ('prices.csv', f, 'text/csv'))])
        resp = client.get('/api/kb/docs/prices.csv')
        assert resp.status_code == 200
        data = resp.json()
        assert data['name'] == 'prices.csv'
        assert '|' in data['markdown']

    def test_get_missing_404(self, client):
        resp = client.get('/api/kb/docs/nonexistent.csv')
        assert resp.status_code == 404


class TestPut:
    def test_put_updates_and_reindexes(self, client, tmp_path):
        # First upload something so the doc exists
        csv_path = tmp_path / 'prices.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['Preke', 'Kaina'])
            w.writerow(['Varztai', '1.50'])
        with csv_path.open('rb') as f:
            client.post('/api/kb/docs', files=[('files', ('prices.csv', f, 'text/csv'))])

        # Update with new markdown
        new_md = '# Naujas\n\nUnikalus žodis zebras'
        resp = client.put('/api/kb/docs/prices.csv', json={'markdown': new_md})
        assert resp.status_code == 200
        data = resp.json()
        assert data['name'] == 'prices.csv'
        assert data['chunks'] > 0

        # Retrieve should find the new content
        idx = client.app.state.index
        results = idx.retrieve('zebras')
        assert len(results) >= 1
        assert results[0].doc == 'prices.csv'


class TestDelete:
    def test_delete_removes_and_clears_index(self, client, tmp_path):
        # Upload and update with searchable content
        csv_path = tmp_path / 'prices.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['Preke', 'Kaina'])
            w.writerow(['Varztai', '1.50'])
        with csv_path.open('rb') as f:
            client.post('/api/kb/docs', files=[('files', ('prices.csv', f, 'text/csv'))])

        # Update with unique content
        new_md = '# Naujas\n\nUnikalus žodis zebras'
        client.put('/api/kb/docs/prices.csv', json={'markdown': new_md})

        # Delete
        resp = client.delete('/api/kb/docs/prices.csv')
        assert resp.status_code == 200
        data = resp.json()
        assert data['name'] == 'prices.csv'
        assert data['removed'] is True

        # Retrieve should return nothing for that doc
        idx = client.app.state.index
        results = idx.retrieve('zebras')
        for r in results:
            assert r.doc != 'prices.csv'

    def test_delete_missing_404(self, client):
        resp = client.delete('/api/kb/docs/nonexistent.csv')
        assert resp.status_code == 404
