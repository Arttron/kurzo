"""Shared channel logic: secrets, pairing, incoming message -> stored chat turn -> reply."""

from __future__ import annotations

import json
import logging
import os
import secrets
import time
from pathlib import Path

from kit.ask_api import data_dir

log = logging.getLogger(__name__)

CODE_TTL_S = 600
MAX_ATTEMPTS = 5

MSG_PAIRED = 'Prisijungta. Galite užduoti klausimus.'
MSG_BAD_CODE = 'Neteisingas arba pasibaigęs kodas.'
MSG_NOT_PAIRED = 'Šis pokalbis neprijungtas. Įveskite /start <kodas> iš Local AI Kit nustatymų.'
MSG_FAILED = 'Atsiprašome, nepavyko atsakyti. Bandykite vėliau.'


# --- bot tokens: never in build.json ---------------------------------------

def token_path(channel: str) -> Path:
    return data_dir() / 'secrets' / f'{channel}_token'


def save_token(channel: str, token: str) -> None:
    token = token.strip()
    if not token or any(c.isspace() for c in token):
        raise ValueError('token must be a non-empty string without whitespace')
    p = token_path(channel)
    p.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(p.parent, 0o700)
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(token)
    os.chmod(p, 0o600)


def load_token(channel: str) -> str | None:
    try:
        return token_path(channel).read_text().strip() or None
    except FileNotFoundError:
        return None


def clear_token(channel: str) -> None:
    token_path(channel).unlink(missing_ok=True)


# --- pairing ----------------------------------------------------------------

class PairingState:
    """Paired chat ids and a one-time code, stored as JSON.

    The code expires after CODE_TTL_S and is dropped after MAX_ATTEMPTS wrong tries,
    so it cannot be guessed by someone who finds the bot.
    """

    def __init__(self, path: Path):
        self._path = path
        obj = json.loads(path.read_text()) if path.exists() else {}
        self.paired: list = obj.get('paired', [])
        self.code: str | None = obj.get('code')
        self.expires: float = obj.get('expires', 0)
        self.attempts: int = obj.get('attempts', 0)

    def new_code(self) -> str:
        self.code = str(secrets.randbelow(10**6)).zfill(6)
        self.expires = time.time() + CODE_TTL_S
        self.attempts = 0
        self.save()
        return self.code

    def pair(self, chat_id, code: str) -> bool:
        if not self.code or time.time() > self.expires:
            return False
        if not secrets.compare_digest(code.strip(), self.code):
            self.attempts += 1
            if self.attempts >= MAX_ATTEMPTS:
                self.code = None
            self.save()
            return False
        if chat_id not in self.paired:
            self.paired.append(chat_id)
        self.code = None
        self.save()
        return True

    def unpair(self, chat_id) -> None:
        if chat_id in self.paired:
            self.paired.remove(chat_id)
            self.save()

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps({
            'paired': self.paired, 'code': self.code, 'expires': self.expires, 'attempts': self.attempts,
        }))


def pairing_path(channel: str) -> Path:
    return data_dir() / f'{channel}.json'


# --- message handling ---------------------------------------------------------

class ChannelBot:
    """Channel-independent handling. Subclasses parse their updates and call on_message."""

    channel = ''

    def __init__(self, api, chats, pairing: PairingState, build, answer):
        # api: has send_message(chat_id, text); answer(question, history, use_kb) -> (text, sources)
        self.api = api
        self.chats = chats
        self.pairing = pairing
        self.build = build
        self.answer = answer

    def cfg(self, key: str, default=None):
        return self.build.get(f'channels.{self.channel}.{key}', default)

    def allowed(self, chat_id) -> bool:
        return chat_id in self.pairing.paired or chat_id in self.cfg('allowed_chat_ids', [])

    def on_message(self, chat_id, text: str, name: str | None = None) -> None:
        text = text.strip()
        if not text:
            return

        cmd, _, arg = text.partition(' ')
        if cmd in ('/start', '/pair') and arg.strip():
            ok = self.pairing.pair(chat_id, arg)
            self.api.send_message(chat_id, MSG_PAIRED if ok else MSG_BAD_CODE)
            return

        if not self.allowed(chat_id):
            self.api.send_message(chat_id, MSG_NOT_PAIRED)
            return

        chat = self.chats.find_external(self.channel, str(chat_id))
        if chat is None:
            configured = self.cfg('kb_ids', None)  # an explicit [] means: no knowledge base
            kb_ids = list(configured) if configured is not None else (['main'] if self.cfg('use_kb', True) else [])
            chat = self.chats.create(
                title=f'{name or chat_id} ({self.channel.capitalize()})',
                kb_ids=kb_ids,
                channel=self.channel,
                external_id=str(chat_id),
            )

        history = self.chats.history(chat['id'], int(self.build.get('chat.history_turns', 6)))
        self.chats.add_message(chat['id'], 'user', text)
        try:
            reply, sources = self.answer(text, history, chat.get('kb_ids', chat.get('use_kb')))
        except Exception:
            log.exception('%s: answer failed for chat %s', self.channel, chat_id)
            self.api.send_message(chat_id, MSG_FAILED)
            return

        self.chats.add_message(chat['id'], 'assistant', reply, sources or None)
        if self.cfg('quote_sources', False) and sources:
            reply += '\n\n' + '\n'.join(f"[{s['n']}] {s['source']}" for s in sources)
        self.api.send_message(chat_id, reply)


def make_answer(get_index, excerpts_fn=None):
    """answer(question, history, kb) -> (text, sources) using the chat model and the knowledge base."""
    from kit import chat

    def answer(question: str, history: list[dict], kb) -> tuple[str, list[dict]]:
        if not kb:
            excerpts = None
        elif excerpts_fn is not None and isinstance(kb, list):
            excerpts = excerpts_fn(kb, question, None)
        elif get_index:
            excerpts = get_index().excerpts(question)
        else:
            excerpts = None
        text = ''.join(chat.stream_chat(question, history, excerpts))
        sources = [{'n': e.n, 'source': e.source, 'text': e.text} for e in excerpts or []]
        return text, sources

    return answer
