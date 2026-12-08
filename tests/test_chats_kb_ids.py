"""Tests for kb_ids (list of knowledge-base IDs) in ChatStore."""

import json
import sqlite3

import pytest

from kit.chats import ChatStore


@pytest.fixture
def store(tmp_path):
    path = str(tmp_path / "test_chats_kb_ids.db")
    s = ChatStore(path)
    yield s
    s.close()


class TestCreateWithKbIds:
    def test_explicit_kb_ids(self, store):
        chat = store.create(kb_ids=["main", "sutartys"])
        assert chat["kb_ids"] == ["main", "sutartys"]
        assert chat["use_kb"] is True

    def test_create_use_kb_true_defaults_to_main(self, store):
        chat = store.create(use_kb=True)
        assert chat["kb_ids"] == ["main"]
        assert chat["use_kb"] is True

    def test_create_defaults_empty(self, store):
        chat = store.create()
        assert chat["kb_ids"] == []
        assert chat["use_kb"] is False

    def test_get_returns_kb_ids_list(self, store):
        chat = store.create(kb_ids=["a", "b"])
        got = store.get(chat["id"])
        assert got["kb_ids"] == ["a", "b"]


class TestUpdateKbIds:
    def test_update_kb_ids_empty_sets_use_kb_false(self, store):
        chat = store.create(kb_ids=["main"])
        updated = store.update(chat["id"], kb_ids=[])
        assert updated["kb_ids"] == []
        assert updated["use_kb"] is False

    def test_update_use_kb_true_sets_main(self, store):
        chat = store.create()
        updated = store.update(chat["id"], use_kb=True)
        assert updated["kb_ids"] == ["main"]
        assert updated["use_kb"] is True

    def test_update_kb_ids_string_raises(self, store):
        chat = store.create()
        with pytest.raises(ValueError, match="list of strings"):
            store.update(chat["id"], kb_ids="x")

    def test_update_kb_ids_with_ints_raises(self, store):
        chat = store.create()
        with pytest.raises(ValueError, match="list of strings"):
            store.update(chat["id"], kb_ids=[1, 2])


class TestListHasKbIds:
    def test_list_rows_have_kb_ids(self, store):
        store.create(kb_ids=["main"])
        store.create()
        rows = store.list()
        kb_ids_list = [r["kb_ids"] for r in rows]
        assert ["main"] in kb_ids_list
        assert [] in kb_ids_list


class TestMigration:
    def test_old_schema_migrates(self, tmp_path):
        db = str(tmp_path / "old.db")
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE chats (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                use_kb INTEGER NOT NULL DEFAULT 0,
                run_id TEXT,
                channel TEXT,
                external_id TEXT,
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT,
                created REAL NOT NULL
            );
            """
        )
        now = 1700000000.0
        conn.execute(
            "INSERT INTO chats (id, title, use_kb, run_id, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            ("a", "no kb", 0, None, now, now),
        )
        conn.execute(
            "INSERT INTO chats (id, title, use_kb, run_id, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            ("b", "kb no run", 1, None, now, now),
        )
        conn.execute(
            "INSERT INTO chats (id, title, use_kb, run_id, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            ("c", "kb with run", 1, "r1", now, now),
        )
        conn.commit()
        conn.close()

        store = ChatStore(db)

        a = store.get("a")
        assert a["kb_ids"] == []
        assert a["use_kb"] is False

        b = store.get("b")
        assert b["kb_ids"] == ["main"]
        assert b["use_kb"] is True

        c = store.get("c")
        assert c["kb_ids"] == ["reconcile"]
        assert c["use_kb"] is True

        # Opening again keeps values
        store2 = ChatStore(db)
        assert store2.get("a")["kb_ids"] == []
        assert store2.get("b")["kb_ids"] == ["main"]
        assert store2.get("c")["kb_ids"] == ["reconcile"]
        store.close()
        store2.close()
