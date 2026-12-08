"""ChannelManager: start/stop channel bots, expose status, manage tokens."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from kit.channels import base, telegram
from kit.channels.base import PairingState, make_answer

if TYPE_CHECKING:
    from kit.build_config import BuildConfig

SUPPORTED = ('telegram',)
KNOWN = ('telegram', 'whatsapp', 'viber')


class ChannelManager:
    def __init__(self, build: BuildConfig, get_chats, get_index, api_factory=None, excerpts_fn=None):
        self.build = build
        self._get_chats = get_chats
        self._get_index = get_index
        self._api_factory = api_factory or telegram.TelegramApi
        self._excerpts_fn = excerpts_fn
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop: threading.Event | None = None
        self.bot_username: str | None = None
        self.last_error: str | None = None
        self._pairing: PairingState | None = None

    # --- pairing -----------------------------------------------------------

    def pairing(self) -> PairingState:
        # one shared object: the running bot must see codes made and chats unpaired through the API
        if self._pairing is None:
            self._pairing = PairingState(base.pairing_path('telegram'))
        return self._pairing

    # --- lifecycle ---------------------------------------------------------

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            if not self.build.enabled('channels.telegram'):
                return False
            token = telegram.load_token()
            if token is None:
                return False
            try:
                api = self._api_factory(token)
                me = api.get_me()
            except Exception as exc:
                self.last_error = str(exc)
                return False
            self.bot_username = me.get('username')
            bot = telegram.TelegramBot(
                api,
                self._get_chats(),
                self.pairing(),
                self.build,
                make_answer(self._get_index, self._excerpts_fn),  # without an index it answers as a general assistant
            )
            stop = threading.Event()
            thread = threading.Thread(target=bot.run, args=(stop,), daemon=True, name='telegram')
            thread.start()
            self._stop = stop
            self._thread = thread
            self.last_error = None
            return True

    def stop(self) -> None:
        with self._lock:
            if self._stop is not None:
                self._stop.set()
            if self._thread is not None:
                self._thread.join(timeout=2)
            self._thread = None
            self._stop = None

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # --- token management --------------------------------------------------

    def set_token(self, token: str) -> dict:
        token = token.strip()
        api = self._api_factory(token)
        try:
            api.get_me()
        except Exception as exc:
            raise ValueError(str(exc)) from None
        telegram.save_token(token)
        self.stop()
        self.start()
        return self.status()['telegram']

    def clear_token(self) -> None:
        self.stop()
        telegram.clear_token()
        self.bot_username = None

    # --- status ------------------------------------------------------------

    def status(self) -> dict:
        p = self.pairing()
        code_active = bool(p.code and time.time() < p.expires)
        tg = {
            'enabled': self.build.enabled('channels.telegram'),
            'supported': True,
            'configured': telegram.load_token() is not None,
            'running': self.running(),
            'bot_username': self.bot_username,
            'paired': p.paired,
            'code_active': code_active,
            'code_expires': p.expires if p.code else None,
            'last_error': self.last_error,
        }
        result: dict = {'telegram': tg}
        for ch in ('whatsapp', 'viber'):
            result[ch] = {
                'enabled': self.build.enabled(f'channels.{ch}'),
                'supported': False,
            }
        return result
