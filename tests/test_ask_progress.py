"""Tests for progress events in /api/ask SSE stream."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import kit.chat
from kit.ask_api import create_router
from kit.search import SearchIndex
from kit.store import Store


def _fake_stream_answer(question, excerpts):
    yield 'Labas'
    yield ' [1]'


@pytest.fixture(autouse=True)
def _monkeypatch_stream_answer(monkeypatch):
    monkeypatch.setattr(kit.chat, 'stream_answer', _fake_stream_answer)


@pytest.fixture()
def app():
    a = FastAPI()
    a.state.index = SearchIndex(
        Store(),
        embedder=lambda texts: [[1.0, 0.0] for _ in texts],
    )
    a.state.runs = {}
    a.include_router(
        create_router(lambda: a.state.index, lambda: a.state.runs),
    )
    return a


@pytest.fixture()
def client(app):
    return TestClient(app)


def _parse_sse(body: bytes):
    """Return list of (event_name, data_dict) from SSE body."""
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


class TestAskProgress:
    def test_progress_events_order_and_content(self, client):
        resp = client.post('/api/ask', json={'question': 'Kas?'})
        assert resp.status_code == 200
        events = _parse_sse(resp.content)
        event_names = [e[0] for e in events]

        # Exact order: progress, sources, progress, token(s), done
        assert event_names == ['progress', 'sources', 'progress', 'token', 'token', 'done']

        # First progress: stage = "search"
        assert events[0][1] == {'stage': 'search'}

        # Second progress: stage = "generate", count matches sources length
        sources_data = events[1][1]
        generate_progress = events[2][1]
        assert generate_progress['stage'] == 'generate'
        assert generate_progress['count'] == len(sources_data)
