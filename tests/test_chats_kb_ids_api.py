"""Tests for kb_ids support in the chats API router and channel answer helpers."""

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kit import chat as chat_mod
from kit.build_config import BuildConfig
from kit.chat import Excerpt
from kit.chats import ChatStore
from kit.chats_api import create_chats_router
from kit.channels.base import make_answer


class FakeStream:
    """Records its call args and yields predetermined tokens."""

    def __init__(self):
        self.last_args = None

    def __call__(self, question, history, excerpts, lang=None):
        self.last_args = (question, history, excerpts, lang)
        yield 'ok'


@pytest.fixture
def fake_stream(monkeypatch):
    fs = FakeStream()
    monkeypatch.setattr(chat_mod, 'stream_chat', fs)
    return fs


def parse_sse(response_text):
    """Parse SSE response text into list of (event_name, data_dict)."""
    results = []
    for block in response_text.split('\n\n'):
        block = block.strip()
        if not block:
            continue
        event = None
        data = None
        for line in block.split('\n'):
            if line.startswith('event: '):
                event = line[7:]
            elif line.startswith('data: '):
                data = json.loads(line[6:])
        if event is not None and data is not None:
            results.append((event, data))
    return results


def make_client_with_excerpts_fn(excerpts_fn, build=None, runs=None):
    """Build a FastAPI TestClient with excerpts_fn support."""
    store = ChatStore(':memory:')
    app = FastAPI()
    app.include_router(
        create_chats_router(
            lambda: store,
            None,  # no get_index — using excerpts_fn instead
            lambda: runs or {'r1': {'results': []}},
            build or BuildConfig(),
            excerpts_fn=excerpts_fn,
        )
    )
    return TestClient(app), store


# ---- 1. POST /api/chats with kb_ids ----

def test_create_with_kb_ids(fake_stream):
    calls = []

    def excerpts_fn(kb_ids, question, run):
        calls.append((kb_ids, question, run))
        return [Excerpt(1, 'KB A · a.pdf', 'txt')]

    client, store = make_client_with_excerpts_fn(excerpts_fn)
    resp = client.post('/api/chats', json={'kb_ids': ['main', 'x']})
    assert resp.status_code == 200
    data = resp.json()
    assert data['kb_ids'] == ['main', 'x']
    assert data['use_kb'] is True


# ---- 2. POST /api/chats with default kb (kb_default false) ----

def test_create_default_kb_off(fake_stream):
    def excerpts_fn(kb_ids, question, run):
        return [Excerpt(1, 'KB A · a.pdf', 'txt')]

    client, store = make_client_with_excerpts_fn(excerpts_fn, build=BuildConfig())
    # BuildConfig() default: chat.kb_default = False
    assert BuildConfig().get('chat.kb_default', False) is False
    resp = client.post('/api/chats', json={})
    assert resp.status_code == 200
    data = resp.json()
    assert data['kb_ids'] == []
    assert data['use_kb'] is False


# ---- 3. POST with run_id -> kb_ids = ['reconcile']; bad run_id -> 404 ----

def test_create_with_run_id(fake_stream):
    def excerpts_fn(kb_ids, question, run):
        return [Excerpt(1, 'KB A · a.pdf', 'txt')]

    client, store = make_client_with_excerpts_fn(excerpts_fn)
    resp = client.post('/api/chats', json={'run_id': 'r1'})
    assert resp.status_code == 200
    data = resp.json()
    assert data['kb_ids'] == ['reconcile']
    assert data['use_kb'] is True

    # Bad run_id -> 404
    resp2 = client.post('/api/chats', json={'run_id': 'nope'})
    assert resp2.status_code == 404


# ---- 4. PATCH kb_ids ----

def test_patch_kb_ids(fake_stream):
    def excerpts_fn(kb_ids, question, run):
        return [Excerpt(1, 'KB A · a.pdf', 'txt')]

    client, store = make_client_with_excerpts_fn(excerpts_fn)
    chat_id = client.post('/api/chats', json={'kb_ids': ['main']}).json()['id']

    resp = client.patch(f'/api/chats/{chat_id}', json={'kb_ids': ['x']})
    assert resp.status_code == 200
    assert resp.json()['kb_ids'] == ['x']


# ---- 5. Message on chat with kb_ids -> excerpts_fn called, SSE contains source ----

def test_message_with_kb_ids_calls_excerpts_fn(fake_stream):
    calls = []

    def excerpts_fn(kb_ids, question, run):
        calls.append((kb_ids, question, run))
        return [Excerpt(1, 'KB A · a.pdf', 'txt')]

    client, store = make_client_with_excerpts_fn(excerpts_fn)
    chat_id = client.post('/api/chats', json={'kb_ids': ['main', 'x']}).json()['id']

    resp = client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Kas yra?'})
    assert resp.status_code == 200
    events = parse_sse(resp.text)

    # excerpts_fn was called with (['main', 'x'], 'Kas yra?', None)
    assert len(calls) == 1
    kb_ids_arg, question_arg, run_arg = calls[0]
    assert kb_ids_arg == ['main', 'x']
    assert question_arg == 'Kas yra?'
    assert run_arg is None

    # SSE body contains the source from the excerpt
    sources_events = [e for e in events if e[0] == 'sources']
    assert len(sources_events) == 1
    assert 'KB A · a.pdf' in sources_events[0][1][0]['source']


# ---- 6. Message on chat with empty kb_ids -> excerpts_fn NOT called ----

def test_message_empty_kb_ids_no_search(fake_stream):
    calls = []

    def excerpts_fn(kb_ids, question, run):
        calls.append((kb_ids, question, run))
        return [Excerpt(1, 'KB A · a.pdf', 'txt')]

    client, store = make_client_with_excerpts_fn(excerpts_fn)
    chat_id = client.post('/api/chats', json={}).json()['id']
    assert client.get(f'/api/chats/{chat_id}').json()['chat']['kb_ids'] == []

    resp = client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Kas?'})
    assert resp.status_code == 200
    events = parse_sse(resp.text)

    # excerpts_fn should NOT have been called
    assert len(calls) == 0
    assert not any(e[0] == 'sources' for e in events)


# ---- 7. make_answer with excerpts_fn and kb list -> excerpts_fn called; kb=[] -> not called ----

def test_make_answer_with_excerpts_fn(fake_stream):
    calls = []

    def excerpts_fn(kb_ids, question, run):
        calls.append((kb_ids, question, run))
        return [Excerpt(1, 'src', 'text')]

    answer_fn = make_answer(None, excerpts_fn=excerpts_fn)

    # kb is a list -> excerpts_fn called
    text, sources = answer_fn('question', [], ['k1'])
    assert len(calls) == 1
    assert calls[0][0] == ['k1']
    assert calls[0][1] == 'question'
    assert calls[0][2] is None

    # kb is empty -> excerpts_fn NOT called
    calls.clear()
    text2, sources2 = answer_fn('question2', [], [])
    assert len(calls) == 0
    assert sources2 == []
