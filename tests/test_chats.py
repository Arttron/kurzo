# tests/test_chats.py
"""Tests for kit.chats (ChatStore) and new chat.py functions."""

import json
import time
from unittest.mock import MagicMock

import pytest

from kit.chat import (
    GENERAL_PROMPT,
    NO_ANSWER,
    SYSTEM_PROMPT,
    Excerpt,
    _lang_hint,
    build_chat_messages,
    build_messages,
    stream_answer,
    stream_chat,
)
from kit.chats import ChatStore


# ---------------------------------------------------------------------------
# ChatStore tests
# ---------------------------------------------------------------------------

class TestChatStore:

    @pytest.fixture
    def store(self):
        s = ChatStore()
        yield s
        s.close()

    @pytest.fixture
    def two_chats(self, store):
        c1 = store.create(title="Alpha")
        time.sleep(0.001)
        c2 = store.create(title="Beta")
        return c1, c2

    # --- create / get / list ---

    def test_create_and_get(self, store):
        c = store.create(title="Test", use_kb=True)
        assert c["title"] == "Test"
        assert c["use_kb"] is True
        assert c["id"] is not None
        g = store.get(c["id"])
        assert g is not None
        assert g["title"] == "Test"
        assert g["use_kb"] is True

    def test_get_missing(self, store):
        assert store.get("nonexistent") is None

    def test_list_order_newest_first(self, store, two_chats):
        c1, c2 = two_chats
        # c1 is older; add a message to c2 so its `updated` stays newer
        store.add_message(c2["id"], "user", "hi")
        lst = store.list()
        assert lst[0]["id"] == c2["id"]
        assert lst[1]["id"] == c1["id"]

    def test_list_order_add_message_bumps_updated(self, store, two_chats):
        """After add_message on the older chat, it appears first."""
        c1, c2 = two_chats
        store.add_message(c1["id"], "user", "new msg")
        lst = store.list()
        assert lst[0]["id"] == c1["id"]

    def test_list_filter_by_run_id(self, store):
        c_a = store.create(run_id="run-1")
        c_b = store.create(run_id="run-2")
        assert len(store.list(run_id="run-1")) == 1
        assert store.list(run_id="run-1")[0]["id"] == c_a["id"]
        assert len(store.list(run_id="run-2")) == 1
        assert store.list(run_id="run-99") == []

    def test_list_message_count(self, store):
        c = store.create()
        store.add_message(c["id"], "user", "one")
        store.add_message(c["id"], "assistant", "two")
        item = store.list()[0]
        assert item["message_count"] == 2

    # --- add_message ---

    def test_add_message_sets_title_from_first_user(self, store):
        c = store.create(title="")
        store.add_message(c["id"], "user", "Hello world")
        g = store.get(c["id"])
        assert g["title"] == "Hello world"

    def test_add_message_title_long_text_cut(self, store):
        c = store.create(title="")
        long_text = "A" * 70
        store.add_message(c["id"], "user", long_text)
        g = store.get(c["id"])
        assert g["title"] == "A" * 60 + "…"

    def test_add_message_assistant_does_not_set_title(self, store):
        c = store.create(title="")
        store.add_message(c["id"], "assistant", "I am assistant")
        g = store.get(c["id"])
        assert g["title"] == ""

    def test_add_message_sources_roundtrip(self, store):
        c = store.create()
        sources = [{"doc": "a.pdf", "page": 1}]
        store.add_message(c["id"], "assistant", "Reply", sources=sources)
        msgs = store.messages(c["id"])
        assert msgs[0]["sources"] == sources

    def test_add_message_sources_none(self, store):
        c = store.create()
        store.add_message(c["id"], "user", "hi")
        msgs = store.messages(c["id"])
        assert msgs[0]["sources"] is None

    def test_add_message_invalid_role(self, store):
        c = store.create()
        with pytest.raises(ValueError):
            store.add_message(c["id"], "system", "nope")

    def test_add_message_unknown_chat(self, store):
        with pytest.raises(KeyError):
            store.add_message("no-such-chat", "user", "hi")

    # --- update ---

    def test_update_title(self, store):
        c = store.create(title="Old")
        updated = store.update(c["id"], title="New")
        assert updated["title"] == "New"
        assert updated["use_kb"] is False

    def test_update_use_kb(self, store):
        c = store.create()
        updated = store.update(c["id"], use_kb=True)
        assert updated["use_kb"] is True
        assert updated["title"] == ""

    def test_update_unknown_returns_none(self, store):
        assert store.update("nope", title="X") is None

    # --- delete ---

    def test_delete_removes_chat_and_messages(self, store):
        c = store.create()
        store.add_message(c["id"], "user", "msg")
        assert store.delete(c["id"]) is True
        assert store.get(c["id"]) is None
        assert store.messages(c["id"]) == []

    # --- history ---

    def test_history_turns_1(self, store):
        c = store.create()
        store.add_message(c["id"], "user", "q1")
        store.add_message(c["id"], "assistant", "a1")
        store.add_message(c["id"], "user", "q2")
        hist = store.history(c["id"], turns=1)
        assert len(hist) == 2
        # chronological order: a1 came before q2
        assert hist[0] == {"role": "assistant", "content": "a1"}
        assert hist[1] == {"role": "user", "content": "q2"}

    def test_history_turns_0(self, store):
        c = store.create()
        store.add_message(c["id"], "user", "q")
        assert store.history(c["id"], turns=0) == []

    # --- find_external ---

    def test_find_external(self, store):
        c = store.create(channel="telegram", external_id="42")
        found = store.find_external("telegram", "42")
        assert found is not None
        assert found["id"] == c["id"]
        assert store.find_external("telegram", "99") is None

    # --- persistence ---

    def test_persistence(self, tmp_path):
        db = tmp_path / "c.sqlite"
        s1 = ChatStore(db)
        c = s1.create(title="Persisted")
        s1.add_message(c["id"], "user", "hello")
        s1.close()
        s2 = ChatStore(db)
        g = s2.get(c["id"])
        assert g is not None
        assert g["title"] == "Persisted"
        assert len(s2.messages(c["id"])) == 1
        s2.close()


# ---------------------------------------------------------------------------
# _lang_hint tests
# ---------------------------------------------------------------------------

class TestLangHint:

    def test_cyrillic(self):
        assert "rusų kalba" in _lang_hint("Привет", None)

    def test_lang_ru(self):
        assert "rusų kalba" in _lang_hint("Hello", "ru")

    def test_lang_en(self):
        assert _lang_hint("Hello", "en") == "\n\nAnswer in English."

    def test_default(self):
        assert _lang_hint("Sveika", "lt") == ""


# ---------------------------------------------------------------------------
# build_chat_messages tests
# ---------------------------------------------------------------------------

class TestBuildChatMessages:

    def test_no_kb_system_prompt(self):
        msgs = build_chat_messages("Klausimas?", [], None, lang="lt")
        assert msgs[0] == {"role": "system", "content": GENERAL_PROMPT}

    def test_no_kb_history_in_middle(self):
        history = [{"role": "user", "content": "prev"}, {"role": "assistant", "content": "reply"}]
        msgs = build_chat_messages("Klausimas?", history, None)
        assert msgs[1] == history[0]
        assert msgs[2] == history[1]
        assert msgs[-1]["role"] == "user"
        assert msgs[-1]["content"].startswith("Klausimas?")

    def test_with_excerpts_system_prompt(self):
        excerpts = [Excerpt(1, "a.pdf", "tekstas")]
        msgs = build_chat_messages("K?", [], excerpts)
        assert msgs[0]["content"] == SYSTEM_PROMPT
        assert "Ištraukos:" in msgs[-1]["content"]

    def test_with_excerpts_lang_en(self):
        excerpts = [Excerpt(1, "a.pdf", "tekstas")]
        msgs = build_chat_messages("K?", [], excerpts, lang="en")
        assert msgs[-1]["content"].endswith("\n\nAnswer in English.")


# ---------------------------------------------------------------------------
# stream_chat tests
# ---------------------------------------------------------------------------

class TestStreamChat:

    def test_empty_excerpts_yields_no_answer(self):
        """excerpts=[] → NO_ANSWER, no network."""
        result = list(stream_chat("q", [], excerpts=[]))
        assert result == [NO_ANSWER]

    def test_with_fake_stream_ollama(self, monkeypatch):
        """Monkeypatch _stream_ollama to capture messages and yield tokens."""
        captured = {}

        def fake_stream_ollama(messages, model, url, timeout):
            captured["messages"] = messages
            yield "a"
            yield "b"

        monkeypatch.setattr("kit.chat._stream_ollama", fake_stream_ollama)

        history = [
            {"role": "user", "content": "x"},
            {"role": "assistant", "content": "y"},
        ]
        result = list(stream_chat("q", history))
        assert result == ["a", "b"]
        # system + history[0] + history[1] + user = 4
        assert len(captured["messages"]) == 4
