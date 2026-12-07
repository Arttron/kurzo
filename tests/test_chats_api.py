"""Tests for chats API router (no server, no Ollama, no real index)."""

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kit import chat as chat_mod
from kit.build_config import BuildConfig
from kit.chats import ChatStore
from kit.chats_api import create_chats_router


class FakeIndex:
    def excerpts(self, question, run=None):
        return [SimpleNamespace(n=1, source='a.md · p.1', text='Kaina 10 EUR')]


def make_client(kb=True, runs=None):
    store = ChatStore()
    app = FastAPI()
    app.include_router(
        create_chats_router(
            lambda: store,
            (lambda: FakeIndex()) if kb else None,
            lambda: runs or {},
            BuildConfig(),
        )
    )
    return TestClient(app), store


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


class FakeStream:
    """Records its call args and yields predetermined tokens."""

    last_args = None

    def __init__(self):
        self.last_args = None
        FakeStream.last_args = None

    def __call__(self, question, history, excerpts, lang=None):
        self.last_args = (question, history, excerpts, lang)
        yield 'Labas'
        yield ' pasauli'


@pytest.fixture
def fake_stream(monkeypatch):
    fs = FakeStream()
    monkeypatch.setattr(chat_mod, 'stream_chat', fs)
    return fs


# ---- 1. Create chat, list, get ----

def test_create_list_get(fake_stream):
    client, store = make_client()
    resp = client.post('/api/chats', json={})
    assert resp.status_code == 200
    data = resp.json()
    assert data['use_kb'] is False
    chat_id = data['id']

    resp = client.get('/api/chats')
    assert len(resp.json()['chats']) == 1

    resp = client.get(f'/api/chats/{chat_id}')
    assert resp.status_code == 200
    assert resp.json()['chat']['id'] == chat_id
    assert resp.json()['messages'] == []


# ---- 2. Patch title and use_kb ----

def test_patch_title_and_use_kb(fake_stream):
    client, store = make_client()
    chat_id = client.post('/api/chats', json={}).json()['id']

    resp = client.patch(f'/api/chats/{chat_id}', json={'title': 'New', 'use_kb': True})
    assert resp.status_code == 200
    assert resp.json()['title'] == 'New'
    assert resp.json()['use_kb'] is True

    # Without KB support, PATCH use_kb=True keeps use_kb False
    chat_id2 = client.post('/api/chats', json={}).json()['id']
    assert client.get(f'/api/chats/{chat_id2}').json()['chat']['use_kb'] is False
    no_kb_app = FastAPI()
    no_kb_app.include_router(
        create_chats_router(
            lambda: store,
            None,  # no KB
            lambda: {},
            BuildConfig(),
        )
    )
    client2 = TestClient(no_kb_app)
    resp2 = client2.patch(f'/api/chats/{chat_id2}', json={'use_kb': True})
    assert resp2.json()['use_kb'] is False


# ---- 3. Delete ----

def test_delete(fake_stream):
    client, store = make_client()
    chat_id = client.post('/api/chats', json={}).json()['id']

    resp = client.delete(f'/api/chats/{chat_id}')
    assert resp.status_code == 200

    resp = client.delete(f'/api/chats/{chat_id}')
    assert resp.status_code == 404

    resp = client.get(f'/api/chats/{chat_id}')
    assert resp.status_code == 404


# ---- 4. Run_id validation ----

def test_run_id_validation(fake_stream):
    client, store = make_client(runs={})
    resp = client.post('/api/chats', json={'run_id': 'nope'})
    assert resp.status_code == 404

    client2, _ = make_client(runs={'r1': {}})
    resp = client2.post('/api/chats', json={'run_id': 'r1'})
    assert resp.status_code == 200
    data = resp.json()
    assert data['use_kb'] is True
    assert data['run_id'] == 'r1'

    resp = client2.get('/api/chats?run_id=r1')
    assert len(resp.json()['chats']) == 1


# ---- 5. Message without KB ----

def test_message_no_kb(fake_stream):
    client, store = make_client()
    chat_id = client.post('/api/chats', json={}).json()['id']

    resp = client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Kas yra?'})
    events = parse_sse(resp.text)

    event_names = [e[0] for e in events]
    assert event_names.count('token') == 2
    assert 'done' in event_names
    assert not any(e[0] == 'sources' for e in events)
    assert fake_stream.last_args[2] is None

    msgs = store.messages(chat_id)
    assert msgs[0]['role'] == 'user' and msgs[0]['content'] == 'Kas yra?'
    assert msgs[1]['role'] == 'assistant' and msgs[1]['content'] == 'Labas pasauli'

    done_data = [e[1] for e in events if e[0] == 'done'][0]
    assert done_data['title'] == 'Kas yra?'


# ---- 6. Message with KB ----

def test_message_with_kb(fake_stream):
    client, store = make_client()
    chat_id = client.post('/api/chats', json={'use_kb': True}).json()['id']

    resp = client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Kaina?'})
    events = parse_sse(resp.text)

    sources_events = [e for e in events if e[0] == 'sources']
    assert len(sources_events) == 1
    assert sources_events[0][1][0]['source'] == 'a.md · p.1'

    assert len(fake_stream.last_args[2]) == 1

    msgs = store.messages(chat_id)
    assert msgs[1]['sources'] is not None


# ---- 7. History passed on second message ----

def test_history_on_second_message(fake_stream):
    client, store = make_client()
    chat_id = client.post('/api/chats', json={}).json()['id']

    client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Pirmas'})
    client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Antras'})

    question, history, excerpts, lang = fake_stream.last_args
    assert question == 'Antras'
    assert len(history) == 2
    assert history[0]['role'] == 'user'
    assert history[1]['role'] == 'assistant'


# ---- 8. stream_chat raises ChatError ----

def test_stream_chat_error(fake_stream, monkeypatch):
    def raising(*a, **k):
        raise chat_mod.ChatError('down')

    monkeypatch.setattr(chat_mod, 'stream_chat', raising)

    client, store = make_client()
    chat_id = client.post('/api/chats', json={}).json()['id']

    resp = client.post(f'/api/chats/{chat_id}/messages', json={'content': 'Fail'})
    events = parse_sse(resp.text)

    error_events = [e for e in events if e[0] == 'error']
    assert len(error_events) == 1
    assert error_events[0][1] == 'down'

    done_events = [e for e in events if e[0] == 'done']
    assert len(done_events) == 1
    assert done_events[0][1]['message_id'] is None
