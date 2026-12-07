"""Tests for ask_api router (no network)."""

import json
import pathlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import kit.chat
from kit.ask_api import create_router
from kit.build_config import BuildConfig
from kit.kb_api import create_kb_router
from kit.kb_store import KbStore
from kit.chat import ChatError
from kit.search import SearchIndex
from kit.store import Store

_demo_dir = pathlib.Path(__file__).resolve().parent.parent / 'demo'


def _fake_stream_answer(question, excerpts):
    yield 'Labas'
    yield ' [1]'


@pytest.fixture(autouse=True)
def _monkeypatch_stream_answer(monkeypatch):
    monkeypatch.setattr(kit.chat, 'stream_answer', _fake_stream_answer)


@pytest.fixture()
def app(tmp_path):
    a = FastAPI()
    kb = KbStore(tmp_path / 'kb')
    a.state.index = SearchIndex(
        Store(),
        embedder=lambda texts: [[1.0, 0.0] for _ in texts],
    )
    a.state.runs = {}
    a.include_router(
        create_router(lambda: a.state.index, lambda: a.state.runs),
    )
    build = BuildConfig({'modules': {'kb': {'docling': {'enabled': False}}}})
    a.include_router(create_kb_router(lambda: a.state.index, lambda: kb, build))
    return a


@pytest.fixture()
def client(app):
    return TestClient(app)


# -- helpers ------------------------------------------------------------------

def _upload(client, path: pathlib.Path):
    with path.open('rb') as f:
        return client.post('/api/index', files=[('files', (path.name, f, 'application/octet-stream'))])


def _parse_sse_lines(body: bytes):
    """Return list of (event, data_dict) from SSE body."""
    text = body.decode()
    results = []
    for block in text.split('\n\n'):
        if not block.strip():
            continue
        lines = block.strip().split('\n')
        event = None
        data = None
        for line in lines:
            if line.startswith('event: '):
                event = line[7:]
            elif line.startswith('data: '):
                data = json.loads(line[6:])
        if event is not None:
            results.append((event, data))
    return results


# -- tests --------------------------------------------------------------------

class TestIndex:
    def test_pdf_and_xlsx(self, client):
        pdf = _demo_dir / 'aktas_118.pdf'
        xlsx = _demo_dir / 'uzsakymai.xlsx'
        with pdf.open('rb') as f1, xlsx.open('rb') as f2:
            resp = client.post(
                '/api/index',
                files=[
                    ('files', ('aktas_118.pdf', f1, 'application/octet-stream')),
                    ('files', ('uzsakymai.xlsx', f2, 'application/octet-stream')),
                ],
            )
        assert resp.status_code == 200
        docs = resp.json()['documents']
        names = {d['name'] for d in docs}
        assert 'aktas_118.pdf' in names
        assert 'uzsakymai.xlsx' in names
        for d in docs:
            assert d['chunks'] > 0
            assert d['error'] is None

    def test_unsupported_type(self, client, tmp_path):
        txt = tmp_path / 'tool.exe'
        txt.write_bytes(b'MZ')
        resp = _upload(client, txt)
        assert resp.status_code == 200
        doc = resp.json()['documents'][0]
        assert doc['name'] == 'tool.exe'
        assert doc['chunks'] == 0
        assert doc['error'] is not None


class TestAsk:
    def _index_demo(self, client):
        """Index both demo files so excerpts are available."""
        pdf = _demo_dir / 'aktas_118.pdf'
        xlsx = _demo_dir / 'uzsakymai.xlsx'
        with pdf.open('rb') as f1, xlsx.open('rb') as f2:
            client.post(
                '/api/index',
                files=[
                    ('files', ('aktas_118.pdf', f1, 'application/octet-stream')),
                    ('files', ('uzsakymai.xlsx', f2, 'application/octet-stream')),
                ],
            )

    def test_basic_ask(self, client):
        self._index_demo(client)
        resp = client.post('/api/ask', json={'question': 'Montavimo darbai'})
        assert resp.status_code == 200
        assert resp.headers['content-type'].startswith('text/event-stream')
        events = _parse_sse_lines(resp.content)
        event_names = [e[0] for e in events]
        # events appear in order: sources, token, done
        assert 'sources' in event_names
        assert 'token' in event_names
        assert 'done' in event_names
        src_idx = event_names.index('sources')
        tok_idx = event_names.index('token')
        don_idx = event_names.index('done')
        assert src_idx < tok_idx < don_idx
        sources = events[src_idx][1]
        assert isinstance(sources, list) and len(sources) > 0
        for item in sources:
            assert {'n', 'source', 'text'}.issubset(item.keys())
        # token data values joined equal 'Labas [1]'
        token_values = [e[1] for e in events if e[0] == 'token']
        assert ''.join(token_values) == 'Labas [1]'

    def test_run_id_not_found(self, client):
        resp = client.post('/api/ask', json={'question': 'x', 'run_id': 'nope'})
        assert resp.status_code == 404

    def test_run_id_sources(self, client):
        import kit.service

        demo_files = sorted(
            p for p in _demo_dir.iterdir()
            if p.suffix.lower() in ('.xlsx', '.csv', '.pdf')
        )
        run = kit.service.run_reconciliation(demo_files)
        client.app.state.runs['r1'] = run
        self._index_demo(client)
        resp = client.post('/api/ask', json={'question': 'x', 'run_id': 'r1'})
        assert resp.status_code == 200
        events = _parse_sse_lines(resp.content)
        sources = [e[1] for e in events if e[0] == 'sources'][0]
        assert sources[0]['source'] == 'aktas_118.pdf · p.1'
        source_values = [s['source'] for s in sources]
        assert 'Suderinimas · UZS-2026-118' in source_values

    def test_chat_error(self, client, monkeypatch):
        def _error_stream(question, excerpts):
            raise ChatError('down')

        monkeypatch.setattr(kit.chat, 'stream_answer', _error_stream)
        self._index_demo(client)
        resp = client.post('/api/ask', json={'question': 'x'})
        assert resp.status_code == 200
        events = _parse_sse_lines(resp.content)
        event_names = [e[0] for e in events]
        assert 'error' in event_names
        # done still emitted after error
        assert events[-1][0] == 'done'

    def test_empty_question(self, client):
        resp = client.post('/api/ask', json={'question': ''})
        assert resp.status_code == 422


class TestWarmup:
    def test_warmup_ok(self, client, monkeypatch):
        def _boom(question, excerpts):
            raise RuntimeError('boom')

        monkeypatch.setattr(kit.chat, 'stream_answer', _boom)
        resp = client.post('/api/warmup')
        assert resp.status_code == 200
        assert resp.json() == {'ok': True}
