"""Tests for kit.channels.telegram — no network required."""

from __future__ import annotations

import json
import os
import stat
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from kit.build_config import BuildConfig
from kit.chats import ChatStore
from kit.channels.telegram import (
    API,
    PairingState,
    TelegramApi,
    TelegramBot,
    clear_token,
    load_token,
    make_answer,
    save_token,
    token_path,
)


# ---------------------------------------------------------------------------
# Token management
# ---------------------------------------------------------------------------

class TestToken:

    @pytest.fixture
    def tmp_data(self, tmp_path, monkeypatch):
        monkeypatch.setenv('KIT_DATA_DIR', str(tmp_path))
        # Re-import so data_dir() picks up the new env
        import importlib
        import kit.ask_api
        importlib.reload(kit.ask_api)
        import kit.channels.telegram
        importlib.reload(kit.channels.telegram)
        return tmp_path

    def test_save_and_load_round_trip(self, tmp_data):
        save_token('abc123')
        assert load_token() == 'abc123'

    def test_save_mode(self, tmp_data):
        save_token('token_value')
        p = token_path()
        assert stat.S_IMODE(p.stat().st_mode) == 0o600
        assert stat.S_IMODE(p.parent.stat().st_mode) == 0o700

    def test_load_missing(self, tmp_data):
        assert load_token() is None

    def test_load_empty(self, tmp_data):
        token_path().parent.mkdir(parents=True, exist_ok=True)
        token_path().write_text('')
        assert load_token() is None

    def test_clear_token(self, tmp_data):
        save_token('x')
        clear_token()
        assert load_token() is None

    def test_save_empty_raises(self, tmp_data):
        with pytest.raises(ValueError):
            save_token('')

    def test_save_whitespace_raises(self, tmp_data):
        with pytest.raises(ValueError):
            save_token('a b')


# ---------------------------------------------------------------------------
# PairingState
# ---------------------------------------------------------------------------

class TestPairingState:

    def test_new_code_is_six_digits(self, tmp_path):
        ps = PairingState(tmp_path / 'p.json')
        code = ps.new_code()
        assert len(code) == 6
        assert code.isdigit()

    def test_pair_wrong_code(self, tmp_path):
        ps = PairingState(tmp_path / 'p.json')
        ps.new_code()
        assert ps.pair(123, '000000') is False

    def test_pair_right_code(self, tmp_path):
        ps = PairingState(tmp_path / 'p.json')
        code = ps.new_code()
        assert ps.pair(123, code) is True
        assert 123 in ps.paired
        assert ps.code is None

    def test_pair_persists(self, tmp_path):
        path = tmp_path / 'p.json'
        ps = PairingState(path)
        code = ps.new_code()
        ps.pair(99, code)
        # Reload from file
        ps2 = PairingState(path)
        assert 99 in ps2.paired
        assert ps2.code is None

    def test_unpair(self, tmp_path):
        ps = PairingState(tmp_path / 'p.json')
        ps.paired.append(77)
        ps.save()
        ps.unpair(77)
        assert 77 not in ps.paired


# ---------------------------------------------------------------------------
# Fake helpers
# ---------------------------------------------------------------------------

class FakeApi:
    """In-memory Telegram API stub."""

    def __init__(self):
        self.sent: list[tuple[int, str]] = []
        self._updates: list[dict] = []

    def set_updates(self, updates: list[dict]):
        self._updates = updates

    def call(self, method, **params):
        if method == 'getUpdates':
            return self._updates
        if method == 'sendMessage':
            self.sent.append((params['chat_id'], params['text']))
            return True
        return True

    def get_updates(self, offset=None, timeout=25):
        return self._updates

    def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))


class FakeAnswer:
    """Always returns a fixed answer with one source."""

    def __call__(self, question, history, use_kb):
        return (
            'Atsakymas',
            [{'n': 1, 'source': 'a.md', 'text': 'x'}],
        )

    def fail(self, question, history, use_kb):
        raise RuntimeError('boom')


# ---------------------------------------------------------------------------
# TelegramBot
# ---------------------------------------------------------------------------

class TestTelegramBot:

    def _make_bot(self, tmp_path, build_data=None):
        api = FakeApi()
        chats = ChatStore()
        pairing = PairingState(tmp_path / 'pairing.json')
        pairing.paired = []
        pairing.code = '123456'
        pairing.expires = time.time() + 600
        if build_data is None:
            build = BuildConfig()
        else:
            build = BuildConfig(build_data)
        answer = FakeAnswer()
        bot = TelegramBot(api, chats, pairing, build, answer)
        bot._chats = chats  # keep reference to close later
        return bot, api, chats, pairing

    def test_unpaired_chat_rejected(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        msg = {
            'update_id': 1,
            'message': {
                'chat': {'id': 999},
                'text': 'Labas',
            },
        }
        bot.handle(msg)
        # No chat created
        assert bot.chats.find_external('telegram', '999') is None
        # Rejection message sent
        texts = [t for (_, t) in api.sent]
        assert any('neprijungtas' in t.lower() for t in texts)

    def test_pair_via_start_command(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        msg = {
            'update_id': 1,
            'message': {
                'chat': {'id': 42},
                'text': '/start 123456',
            },
        }
        bot.handle(msg)
        assert 42 in pairing.paired
        texts = [t for (_, t) in api.sent]
        assert any('Prisijungta' in t for t in texts)

    def test_pair_wrong_code(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        msg = {
            'update_id': 1,
            'message': {
                'chat': {'id': 42},
                'text': '/start 000000',
            },
        }
        bot.handle(msg)
        assert 42 not in pairing.paired
        texts = [t for (_, t) in api.sent]
        assert any('Neteisingas' in t for t in texts)

    def test_question_creates_chat_and_replies(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        pairing.paired.append(100)
        pairing.code = None

        msg = {
            'update_id': 1,
            'message': {
                'chat': {'id': 100, 'first_name': 'Ina'},
                'text': 'Kiek kainuoja?',
            },
        }
        bot.handle(msg)

        chat = chats.find_external('telegram', '100')
        assert chat is not None
        assert 'Telegram' in chat['title']
        assert api.sent[-1][1] == 'Atsakymas'

    def test_second_message_reuses_chat(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        pairing.paired.append(100)
        pairing.code = None

        for i, text in enumerate(['Labas', 'Kaip sekasi?'], 1):
            bot.handle({
                'update_id': i,
                'message': {'chat': {'id': 100, 'first_name': 'Ina'}, 'text': text},
            })

        # Only one chat created
        all_chats = chats.list()
        telegram_chats = [c for c in all_chats if c.get('channel') == 'telegram']
        assert len(telegram_chats) == 1

    def test_quote_sources_appended(self, tmp_path):
        api = FakeApi()
        chats = ChatStore()
        pairing = PairingState(tmp_path / 'p.json')
        pairing.paired = [200]
        pairing.code = None
        build = BuildConfig({
            'modules': {
                'channels': {
                    'telegram': {
                        'quote_sources': True,
                        'use_kb': True,
                    },
                },
                'chat': {'history_turns': 6},
            },
            'languages': ['lt'],
            'default_language': 'lt',
        })
        bot = TelegramBot(api, chats, pairing, build, FakeAnswer())

        bot.handle({
            'update_id': 1,
            'message': {'chat': {'id': 200, 'first_name': 'Tomas'}, 'text': 'Klausimas'},
        })

        last_text = api.sent[-1][1]
        assert '[1] a.md' in last_text

    def test_answer_error_sends_apology(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        pairing.paired.append(300)
        pairing.code = None
        bot.answer = FakeAnswer().fail

        bot.handle({
            'update_id': 1,
            'message': {'chat': {'id': 300, 'first_name': 'Eglė'}, 'text': 'Klausimas'},
        })

        last_text = api.sent[-1][1]
        assert 'Atsiprašome' in last_text

    def test_allowed_chat_ids_bypasses_pairing(self, tmp_path):
        build = BuildConfig({
            'modules': {
                'channels': {
                    'telegram': {
                        'allowed_chat_ids': [777],
                        'use_kb': True,
                    },
                },
                'chat': {'history_turns': 6},
            },
            'languages': ['lt'],
            'default_language': 'lt',
        })
        api = FakeApi()
        chats = ChatStore()
        pairing = PairingState(tmp_path / 'pairing2.json')
        bot = TelegramBot(api, chats, pairing, build, FakeAnswer())

        assert bot.allowed(777) is True

        bot.handle({
            'update_id': 1,
            'message': {'chat': {'id': 777, 'first_name': 'Admin'}, 'text': 'Labas'},
        })

        chat = chats.find_external('telegram', '777')
        assert chat is not None
        assert api.sent[-1][1] == 'Atsakymas'

    def test_poll_once_returns_offset(self, tmp_path):
        bot, api, chats, pairing = self._make_bot(tmp_path)
        pairing.paired.append(500)
        pairing.code = None
        api.set_updates([
            {
                'update_id': 10,
                'message': {'chat': {'id': 500, 'first_name': 'A'}, 'text': 'Hi'},
            },
            {
                'update_id': 11,
                'message': {'chat': {'id': 500, 'first_name': 'A'}, 'text': 'Bye'},
            },
        ])
        offset = bot.poll_once(None)
        assert offset == 12


# ---------------------------------------------------------------------------
# TelegramApi.send_message splits long text
# ---------------------------------------------------------------------------

class TestTelegramApiSplit:

    def test_send_9000_chars_splits_into_3(self):
        api = TelegramApi('fake_token')
        long_text = 'a' * 9000
        calls = []

        def fake_call(method, **params):
            if method == 'sendMessage':
                calls.append(params['text'])
            return True

        with patch.object(api, 'call', side_effect=fake_call):
            api.send_message(1, long_text)

        assert len(calls) == 3
        assert len(calls[0]) == 4000
        assert len(calls[1]) == 4000
        assert len(calls[2]) == 1000


# ---------------------------------------------------------------------------
# make_answer
# ---------------------------------------------------------------------------

class TestMakeAnswer:

    def test_make_answer_returns_text_and_sources(self):
        index = MagicMock()
        index.excerpts.return_value = [
            MagicMock(n=1, source='doc.pdf', text='sample'),
        ]
        from kit.chat import stream_chat as real_stream

        answer_fn = make_answer(lambda: index)

        with patch('kit.chat.stream_chat', return_value=['Hello']):
            text, sources = answer_fn('What?', [], True)
        assert text == 'Hello'
        assert len(sources) == 1
        assert sources[0]['source'] == 'doc.pdf'

    def test_make_answer_no_kb(self):
        index = MagicMock()

        answer_fn = make_answer(lambda: index)

        with patch('kit.chat.stream_chat', return_value=['Hi']):
            text, sources = answer_fn('What?', [], False)
        assert text == 'Hi'
        assert sources == []
        index.excerpts.assert_not_called()


class TestPairingLimits:
    def test_expired_code_rejected(self, tmp_path, monkeypatch):
        from kit.channels import base
        ps = PairingState(tmp_path / 'p.json')
        code = ps.new_code()
        monkeypatch.setattr(base.time, 'time', lambda: ps.expires + 1)
        assert ps.pair(1, code) is False
        assert 1 not in ps.paired

    def test_code_dropped_after_max_attempts(self, tmp_path):
        from kit.channels import base
        ps = PairingState(tmp_path / 'p.json')
        code = ps.new_code()
        wrong = '000000' if code != '000000' else '111111'
        for _ in range(base.MAX_ATTEMPTS):
            assert ps.pair(1, wrong) is False
        assert ps.code is None
        assert ps.pair(1, code) is False

    def test_token_error_does_not_leak_token(self, monkeypatch):
        import urllib.error
        import urllib.request
        from kit.channels.telegram import TelegramApi

        def boom(req, timeout=None):
            raise urllib.error.URLError('no route')
        monkeypatch.setattr(urllib.request, 'urlopen', boom)
        with pytest.raises(RuntimeError) as err:
            TelegramApi('123:SECRET').get_me()
        assert 'SECRET' not in str(err.value)
