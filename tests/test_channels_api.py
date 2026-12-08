"""Channels API: manager + router (no network)."""

import json
import os
import stat
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kit.build_config import BuildConfig
from kit.channels.manager import ChannelManager
from kit.channels_api import create_channels_router
from kit.chats import ChatStore


# --- fake Telegram API (avoids network calls) -------------------------------

class FakeApi:
    """Mimics TelegramApi but returns canned responses."""

    def __init__(self, token):
        self.token = token

    def get_me(self):
        if self.token == 'bad':
            raise RuntimeError('Unauthorized')
        return {'username': 'kit_bot'}

    def get_updates(self, offset, timeout=25):
        time.sleep(0.05)
        return []

    def send_message(self, chat_id, text):
        pass


# --- helpers -----------------------------------------------------------------

def _make_manager(build, tmp_path):
    """Create a ChannelManager backed by FakeApi and a temp data dir."""
    return ChannelManager(
        build,
        lambda: ChatStore(),
        None,  # no search index
        api_factory=lambda t: FakeApi(t),
    )


def _make_app(manager):
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(create_channels_router(lambda: manager))
    return app


# --- tests -------------------------------------------------------------------

@pytest.fixture()
def env(tmp_path, monkeypatch):
    """Point KIT_DATA_DIR at tmp_path so token/pairing files are isolated."""
    monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
    # Force data_dir to re-read env
    import kit.ask_api
    monkeypatch.setattr(kit.ask_api, 'data_dir', lambda: tmp_path)
    import kit.channels.base
    monkeypatch.setattr(kit.channels.base, 'data_dir', lambda: tmp_path)
    return tmp_path


@pytest.fixture()
def build():
    return BuildConfig({'modules': {'channels': {'telegram': {'enabled': True}}}})


class TestStatusNotConfigured:
    """GET /api/channels when no token is saved."""

    def test_status(self, env, build):
        mgr = _make_manager(build, env)
        client = TestClient(_make_app(mgr))
        resp = client.get('/api/channels')
        data = resp.json()
        assert resp.status_code == 200
        tg = data['telegram']
        assert tg['enabled'] is True
        assert tg['supported'] is True
        assert tg['configured'] is False
        assert tg['running'] is False
        assert tg['bot_username'] is None
        assert data['whatsapp']['supported'] is False
        mgr.stop()


class TestPutToken:
    """PUT /api/channels/telegram/token."""

    def test_bad_token_returns_400(self, env, build):
        mgr = _make_manager(build, env)
        client = TestClient(_make_app(mgr))
        resp = client.put('/api/channels/telegram/token', json={'token': 'bad'})
        assert resp.status_code == 400
        assert 'Invalid token' in resp.json()['detail']
        # token file was NOT created
        token_file = env / 'secrets' / 'telegram_token'
        assert not token_file.exists()
        mgr.stop()

    def test_good_token_starts_bot(self, env, build):
        mgr = _make_manager(build, env)
        client = TestClient(_make_app(mgr))
        resp = client.put('/api/channels/telegram/token', json={'token': 'good:token'})
        assert resp.status_code == 200
        tg = resp.json()
        assert tg['running'] is True
        assert tg['configured'] is True
        assert tg['bot_username'] == 'kit_bot'
        # token must NOT appear in the JSON response body
        body = resp.text
        assert 'good:token' not in body
        # token file has restrictive permissions
        token_file = env / 'secrets' / 'telegram_token'
        assert token_file.exists()
        mode = token_file.stat().st_mode & 0o777
        assert mode == 0o600
        mgr.stop()


class TestPairingCode:
    """POST /api/channels/telegram/pairing-code."""

    def test_generates_six_digit_code(self, env, build):
        mgr = _make_manager(build, env)
        client = TestClient(_make_app(mgr))
        resp = client.post('/api/channels/telegram/pairing-code')
        assert resp.status_code == 200
        data = resp.json()
        code = data['code']
        assert len(code) == 6
        assert code.isdigit()
        # status shows code is active
        resp2 = client.get('/api/channels')
        assert resp2.json()['telegram']['code_active'] is True
        mgr.stop()


class TestDeleteToken:
    """DELETE /api/channels/telegram/token."""

    def test_stops_bot_and_clears(self, env, build):
        mgr = _make_manager(build, env)
        client = TestClient(_make_app(mgr))
        # start the bot
        client.put('/api/channels/telegram/token', json={'token': 'good:token'})
        assert client.get('/api/channels').json()['telegram']['running'] is True
        # delete token
        resp = client.delete('/api/channels/telegram/token')
        assert resp.status_code == 200
        tg = resp.json()
        assert tg['running'] is False
        assert tg['configured'] is False
        mgr.stop()


class TestDisabledChannel:
    """Telegram disabled in build config -> 409."""

    def test_put_returns_409(self, env):
        build = BuildConfig({'modules': {'channels': {'telegram': {'enabled': False}}}})
        mgr = _make_manager(build, env)
        client = TestClient(_make_app(mgr))
        resp = client.put('/api/channels/telegram/token', json={'token': 'good:token'})
        assert resp.status_code == 409
        assert 'turned off' in resp.json()['detail']
        mgr.stop()


def test_running_bot_sees_new_pairing_code(tmp_path, monkeypatch):
    monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
    from kit.channels.manager import ChannelManager
    build = BuildConfig({'modules': {'channels': {'telegram': {'enabled': True}}}})
    manager = ChannelManager(build, lambda: ChatStore(), None, api_factory=lambda t: FakeApi(t))
    manager.set_token('good:token')
    code = manager.pairing().new_code()
    assert manager.pairing().pair(7, code) is True
    assert 7 in manager.status()['telegram']['paired']
    manager.stop()
