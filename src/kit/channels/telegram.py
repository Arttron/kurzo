"""Telegram channel: long polling, so the kit needs no public address."""

from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.request

from kit.channels import base
from kit.channels.base import ChannelBot, PairingState, make_answer  # noqa: F401  (re-exported)

log = logging.getLogger(__name__)

CHANNEL = 'telegram'
API = 'https://api.telegram.org/bot{token}/{method}'


def token_path():
    return base.token_path(CHANNEL)


def save_token(token: str) -> None:
    base.save_token(CHANNEL, token)


def load_token() -> str | None:
    return base.load_token(CHANNEL)


def clear_token() -> None:
    base.clear_token(CHANNEL)


class TelegramApi:
    def __init__(self, token: str):
        self.token = token

    def call(self, method: str, **params) -> object:
        req = urllib.request.Request(
            API.format(token=self.token, method=method),
            data=json.dumps(params).encode(),
            headers={'Content-Type': 'application/json'},
        )
        try:
            with urllib.request.urlopen(req, timeout=params.get('timeout', 0) + 10) as resp:
                body = json.loads(resp.read())
        except urllib.error.HTTPError as exc:  # Telegram answers errors with a JSON body
            try:
                body = json.loads(exc.read())
            except Exception:
                raise RuntimeError(f'HTTP {exc.code}') from None
        except urllib.error.URLError as exc:
            raise RuntimeError(str(exc.reason)) from None  # never put the URL (with the token) in errors
        if not body.get('ok'):
            raise RuntimeError(body.get('description', 'Telegram API error'))
        return body['result']

    def get_me(self) -> dict:
        return self.call('getMe')

    def get_updates(self, offset: int | None, timeout: int = 25) -> list[dict]:
        params: dict = {'timeout': timeout, 'allowed_updates': ['message']}
        if offset is not None:
            params['offset'] = offset
        return self.call('getUpdates', **params)

    def send_message(self, chat_id: int, text: str) -> None:
        for i in range(0, max(len(text), 1), 4000):
            self.call('sendMessage', chat_id=chat_id, text=text[i:i + 4000])


class TelegramBot(ChannelBot):
    channel = CHANNEL

    def handle(self, update: dict) -> None:
        msg = update.get('message')
        if not msg or 'text' not in msg:
            return
        chat = msg['chat']
        self.on_message(chat['id'], msg['text'], chat.get('first_name') or chat.get('username'))

    def poll_once(self, offset: int | None) -> int | None:
        for update in self.api.get_updates(offset):
            try:
                self.handle(update)
            except Exception:
                log.exception('telegram: error handling update %s', update.get('update_id'))
            offset = update['update_id'] + 1
        return offset

    def run(self, stop: threading.Event) -> None:
        offset = None
        while not stop.is_set():
            try:
                offset = self.poll_once(offset)
            except Exception as exc:
                log.warning('telegram: poll failed (%s), retrying in 5s', exc)
                stop.wait(5)
