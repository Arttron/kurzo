"""Tests for build-config gated module routing and language hints."""

import pytest
from fastapi.testclient import TestClient

from kit.build_config import BuildConfig
from kit.chat import Excerpt, build_messages
from kit.search import SearchIndex
from kit.server import create_app
from kit.store import Store


@pytest.fixture
def idx():
    """Fake SearchIndex with a no-op embedder."""
    return SearchIndex(
        Store(),
        embedder=lambda texts: [[1.0, 0.0] for _ in texts],
    )


# ── /api/config ──────────────────────────────────────────────────────────


def test_default_config_modules_all_true(idx):
    """Default build (no BuildConfig passed) loads build.json with all modules enabled."""
    app = create_app(index=idx)
    client = TestClient(app)
    resp = client.get('/api/config')
    assert resp.status_code == 200
    body = resp.json()
    assert body['modules'] == {'reconcile': True, 'search': True, 'rerank': True}
    assert body['languages'] == ['lt', 'en', 'ru']


# ── search disabled ─────────────────────────────────────────────────────


def test_search_disabled_ask_returns_404(idx):
    """When search is off, /api/ask route is not registered."""
    build = BuildConfig(modules={'reconcile': True, 'search': False, 'rerank': False})
    app = create_app(index=idx, build=build)
    client = TestClient(app)
    resp = client.post('/api/ask', json={'question': 'x'})
    assert resp.status_code in (404, 405)


def test_search_disabled_demo_still_works(idx):
    """When search is off, /api/demo still returns 200 with results."""
    build = BuildConfig(modules={'reconcile': True, 'search': False, 'rerank': False})
    app = create_app(index=idx, build=build)
    client = TestClient(app)
    resp = client.post('/api/demo')
    assert resp.status_code == 200
    body = resp.json()
    assert 'results' in body


# ── reconcile disabled ──────────────────────────────────────────────────


def test_reconcile_disabled_demo_returns_404(idx):
    """When reconcile is off, /api/demo route is not registered."""
    build = BuildConfig(modules={'reconcile': False, 'search': True, 'rerank': False})
    app = create_app(index=idx, build=build)
    client = TestClient(app)
    resp = client.post('/api/demo')
    assert resp.status_code in (404, 405)


def test_reconcile_disabled_config_shows_false(idx):
    """GET /api/config reflects reconcile=False when build disables it."""
    build = BuildConfig(modules={'reconcile': False, 'search': True, 'rerank': False})
    app = create_app(index=idx, build=build)
    client = TestClient(app)
    resp = client.get('/api/config')
    assert resp.status_code == 200
    body = resp.json()
    assert body['modules']['reconcile'] is False


# ── build_messages language hints ───────────────────────────────────────


def test_build_messages_english_hint():
    """lang='en' appends English hint."""
    msgs = build_messages(
        question='Why?',
        excerpts=[Excerpt(1, 's', 't')],
        lang='en',
    )
    user_content = msgs[1]['content']
    assert user_content.endswith('Answer in English.')


def test_build_messages_russian_hint():
    """lang='ru' appends Russian hint."""
    msgs = build_messages(
        question='Why?',
        excerpts=[Excerpt(1, 's', 't')],
        lang='ru',
    )
    user_content = msgs[1]['content']
    assert 'отвечай на русском' in user_content


def test_build_messages_no_lang_no_hint():
    """Without lang and no Cyrillic, neither hint appears."""
    msgs = build_messages(
        question='Why?',
        excerpts=[Excerpt(1, 's', 't')],
    )
    user_content = msgs[1]['content']
    assert 'Answer in English' not in user_content
    assert 'отвечай на русском' not in user_content


def test_build_messages_cyrillic_overrides_lang():
    """Cyrillic in the question triggers Russian hint even when lang='en'."""
    msgs = build_messages(
        question='Почему?',
        excerpts=[Excerpt(1, 's', 't')],
        lang='en',
    )
    user_content = msgs[1]['content']
    assert 'отвечай на русском' in user_content
    assert 'Answer in English' not in user_content
