"""SQLite store for chat conversations."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid


class ChatStore:
    """Persistent chat conversation store backed by SQLite."""

    def __init__(self, db_path: str = ":memory:"):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                use_kb INTEGER NOT NULL DEFAULT 0,
                run_id TEXT,
                channel TEXT,
                external_id TEXT,
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT,
                created REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_chat_id
                ON messages(chat_id, id);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_chats_channel_external
                ON chats(channel, external_id)
                WHERE channel IS NOT NULL;
            """
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _row(self, row, prefix: str = "") -> dict:
        """Convert a sqlite3.Row to a plain dict with bool casting."""
        d = dict(row)
        if f"{prefix}use_kb" in d:
            d[f"{prefix}use_kb"] = bool(d[f"{prefix}use_kb"])
        return d

    # ------------------------------------------------------------------
    # Chat CRUD
    # ------------------------------------------------------------------

    def create(
        self,
        title: str = "",
        use_kb: bool = False,
        run_id: str | None = None,
        channel: str | None = None,
        external_id: str | None = None,
    ) -> dict:
        now = time.time()
        chat_id = uuid.uuid4().hex
        with self._lock:
            self._conn.execute(
                "INSERT INTO chats (id, title, use_kb, run_id, channel, external_id, created, updated) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (chat_id, title, int(use_kb), run_id, channel, external_id, now, now),
            )
            self._conn.commit()
        return {
            "id": chat_id,
            "title": title,
            "use_kb": use_kb,
            "run_id": run_id,
            "channel": channel,
            "external_id": external_id,
            "created": now,
            "updated": now,
        }

    def get(self, chat_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM chats WHERE id = ?", (chat_id,)
            ).fetchone()
        if row is None:
            return None
        return self._row(row)

    def list(self, run_id: str | None = None) -> list[dict]:
        with self._lock:
            if run_id is not None:
                rows = self._conn.execute(
                    "SELECT c.*, COUNT(m.id) AS message_count "
                    "FROM chats c LEFT JOIN messages m ON m.chat_id = c.id "
                    "WHERE c.run_id = ? "
                    "GROUP BY c.id ORDER BY c.updated DESC",
                    (run_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT c.*, COUNT(m.id) AS message_count "
                    "FROM chats c LEFT JOIN messages m ON m.chat_id = c.id "
                    "GROUP BY c.id ORDER BY c.updated DESC"
                ).fetchall()
        return [self._row(r) for r in rows]

    def update(self, chat_id: str, title: str | None = None, use_kb: bool | None = None) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM chats WHERE id = ?", (chat_id,)
            ).fetchone()
            if row is None:
                return None
            sets: list[str] = []
            values: list = []
            now = time.time()
            if title is not None:
                sets.append("title = ?")
                values.append(title)
            if use_kb is not None:
                sets.append("use_kb = ?")
                values.append(int(use_kb))
            if not sets:
                # Nothing to change but still bump updated
                sets.append("updated = ?")
                values.append(now)
            else:
                sets.append("updated = ?")
                values.append(now)
            values.append(chat_id)
            self._conn.execute(
                f"UPDATE chats SET {', '.join(sets)} WHERE id = ?", values
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM chats WHERE id = ?", (chat_id,)
            ).fetchone()
        return self._row(row)

    def delete(self, chat_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM chats WHERE id = ?", (chat_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    def add_message(
        self,
        chat_id: str,
        role: str,
        content: str,
        sources: list | None = None,
    ) -> dict:
        if role not in ("user", "assistant"):
            raise ValueError(f"role must be 'user' or 'assistant', got {role!r}")
        with self._lock:
            chat = self._conn.execute(
                "SELECT * FROM chats WHERE id = ?", (chat_id,)
            ).fetchone()
            if chat is None:
                raise KeyError(chat_id)
            now = time.time()
            sources_json = json.dumps(sources) if sources is not None else None
            cur = self._conn.execute(
                "INSERT INTO messages (chat_id, role, content, sources, created) "
                "VALUES (?, ?, ?, ?, ?)",
                (chat_id, role, content, sources_json, now),
            )
            msg_id = cur.lastrowid
            # Auto-title from first user message
            new_title = None
            if chat["title"] == "" and role == "user":
                first_line = content.strip().split("\n", 1)[0].strip()
                if len(first_line) > 60:
                    new_title = first_line[:60] + "…"
                else:
                    new_title = first_line
            if new_title is not None:
                self._conn.execute(
                    "UPDATE chats SET title = ?, updated = ? WHERE id = ?",
                    (new_title, now, chat_id),
                )
            else:
                self._conn.execute(
                    "UPDATE chats SET updated = ? WHERE id = ?",
                    (now, chat_id),
                )
            self._conn.commit()
        return {
            "id": msg_id,
            "chat_id": chat_id,
            "role": role,
            "content": content,
            "sources": sources,
            "created": now,
        }

    def messages(self, chat_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE chat_id = ? ORDER BY id ASC",
                (chat_id,),
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            raw = d.pop("sources")
            d["sources"] = json.loads(raw) if raw is not None else None
            result.append(d)
        return result

    def history(self, chat_id: str, turns: int) -> list[dict]:
        if turns == 0:
            return []
        limit = turns * 2
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content FROM messages "
                "WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
                (chat_id, limit),
            ).fetchall()
        msgs = [{"role": r["role"], "content": r["content"]} for r in rows]
        msgs.reverse()
        return msgs

    # ------------------------------------------------------------------
    # External lookup
    # ------------------------------------------------------------------

    def find_external(self, channel: str, external_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM chats WHERE channel = ? AND external_id = ?",
                (channel, external_id),
            ).fetchone()
        if row is None:
            return None
        return self._row(row)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self):
        with self._lock:
            self._conn.close()
