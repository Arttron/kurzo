"""Tests for server search-integration (auto-index, ask, warmup)."""

import time

import pytest

from fastapi.testclient import TestClient

import kit.chat
import kit.search
import kit.convert
import kit.server
from kit.store import Store


@pytest.fixture
def index():
    """SearchIndex with in-memory store and dummy embedder (no network)."""
    store = Store()
    embedder = lambda texts: [[1.0, 0.0] for _ in texts]
    return kit.search.SearchIndex(store, embedder=embedder)


@pytest.fixture
def fake_stream_answer(monkeypatch):
    """Replace kit.chat.stream_answer with a local generator."""
    def _fake(question, excerpts):
        yield 'Atsakymas'

    monkeypatch.setattr('kit.chat.stream_answer', _fake)


class TestAutoIndex:
    """auto_index flag controls whether reconcile/demo files are indexed."""

    def test_auto_index_true_indexes_demo_files(self, index, fake_stream_answer):
        app = kit.server.create_app(index=index, auto_index=True)
        with TestClient(app) as client:
            client.post('/api/demo')
        assert index.store.count() > 0

    def test_auto_index_false_skips_indexing(self, index, fake_stream_answer):
        app = kit.server.create_app(index=index)  # auto_index defaults to False
        with TestClient(app) as client:
            client.post('/api/demo')
        assert index.store.count() == 0


class TestAskEndpoint:
    """POST /api/ask returns SSE with sources and answer."""

    def test_ask_returns_sources_and_answer(self, index, fake_stream_answer):
        app = kit.server.create_app(index=index, auto_index=True)
        with TestClient(app) as client:
            # Index demo files via /api/demo
            resp = client.post('/api/demo')
            run_id = resp.json()['id']

            # Ask a question
            ask_resp = client.post(
                '/api/ask',
                json={'question': 'Kodėl sąskaitos suma didesnė?', 'run_id': run_id},
            )

        text = ask_resp.text

        assert 'event: sources' in text
        assert 'aktas_118.pdf · p.1' in text
        assert 'Atsakymas' in text
        assert 'event: done' in text


class TestHealth:
    """GET /api/health still works with search index injected."""

    def test_health_ok(self, index, fake_stream_answer):
        app = kit.server.create_app(index=index)
        with TestClient(app) as client:
            resp = client.get('/api/health')
        assert resp.status_code == 200


class TestWarmup:
    """warmup_on_start spawns a background warmup call."""

    def test_warmup_called_on_start(self, index, fake_stream_answer, monkeypatch):
        calls = []

        def _recorded_warmup(idx):
            calls.append(idx)

        monkeypatch.setattr(kit.server, 'warmup', _recorded_warmup)
        monkeypatch.setattr(kit.convert, 'preload', lambda build=None: None)

        app = kit.server.create_app(index=index, warmup_on_start=True)

        with TestClient(app):
            pass

        # Poll up to 2 seconds for the background thread to call warmup
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if calls:
                break
            time.sleep(0.05)

        assert len(calls) >= 1
