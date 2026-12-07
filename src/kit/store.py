"""Persistent chunk store backed by SQLite with FTS5 and vector search."""

import re
from dataclasses import dataclass
from pathlib import Path

import numpy
import sqlite3

from kit.chunking import Chunk


@dataclass(frozen=True)
class StoredChunk:
    id: int
    doc: str
    source: str
    heading: str
    text: str


class Store:
    """SQLite-backed store with FTS5 full-text search and cosine-similarity vector search."""

    def __init__(self, db_path: str | Path = ":memory:"):
        # Used from FastAPI worker threads; callers serialize writes.
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc TEXT NOT NULL,
                source TEXT NOT NULL,
                heading TEXT NOT NULL,
                text TEXT NOT NULL,
                embedding BLOB
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts
                USING fts5(text, heading, tokenize='unicode61 remove_diacritics 2');
            """
        )

    def close(self):
        self._conn.close()

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    def add_chunks(self, chunks: list[Chunk], embeddings: list[list[float]] | None = None) -> list[int]:
        if embeddings is not None and len(embeddings) != len(chunks):
            raise ValueError(
                f"embeddings length {len(embeddings)} != chunks length {len(chunks)}"
            )

        ids: list[int] = []
        for i, chunk in enumerate(chunks):
            emb_bytes = None
            if embeddings is not None:
                emb_bytes = numpy.asarray(embeddings[i], dtype=numpy.float32).tobytes()

            cur = self._conn.execute(
                "INSERT INTO chunks (doc, source, heading, text, embedding) VALUES (?, ?, ?, ?, ?)",
                (chunk.doc, chunk.source, chunk.heading, chunk.text, emb_bytes),
            )
            rowid = cur.lastrowid
            ids.append(rowid)

            self._conn.execute(
                "INSERT INTO chunks_fts (rowid, text, heading) VALUES (?, ?, ?)",
                (rowid, chunk.text, chunk.heading),
            )

        self._conn.commit()
        return ids

    def delete_doc(self, doc: str) -> int:
        rows = self._conn.execute(
            "SELECT id FROM chunks WHERE doc = ?", (doc,)
        ).fetchall()
        for (rowid,) in rows:
            self._conn.execute(
                "DELETE FROM chunks_fts WHERE rowid = ?", (rowid,)
            )
        count = self._conn.execute(
            "DELETE FROM chunks WHERE doc = ?", (doc,)
        ).rowcount
        self._conn.commit()
        return count

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def get(self, ids: list[int]) -> list[StoredChunk]:
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        rows = self._conn.execute(
            f"SELECT id, doc, source, heading, text FROM chunks WHERE id IN ({placeholders})",
            ids,
        ).fetchall()
        by_id = {r[0]: StoredChunk(*r) for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    # ------------------------------------------------------------------
    # FTS5 BM25 search
    # ------------------------------------------------------------------

    def bm25_search(self, query: str, limit: int = 30) -> list[tuple[int, float]]:
        words = re.findall(r"\w+", query)
        if not words:
            return []

        match_string = " OR ".join('"' + w + '"' for w in words)

        rows = self._conn.execute(
            "SELECT rowid, bm25(chunks_fts) FROM chunks_fts "
            "WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT ?",
            (match_string, limit),
        ).fetchall()

        return [(rowid, -score) for rowid, score in rows]

    # ------------------------------------------------------------------
    # Vector (cosine similarity) search
    # ------------------------------------------------------------------

    def vector_search(
        self, query_vec: list[float], limit: int = 30
    ) -> list[tuple[int, float]]:
        rows = self._conn.execute(
            "SELECT id, embedding FROM chunks WHERE embedding IS NOT NULL"
        ).fetchall()

        if not rows:
            return []

        matrix = numpy.stack(
            [numpy.frombuffer(emb, dtype=numpy.float32) for _, emb in rows]
        )
        ids = [r[0] for r in rows]

        q = numpy.asarray(query_vec, dtype=numpy.float32)

        # Cosine similarity: (q . x) / (||q|| * ||x||)
        q_norm = numpy.linalg.norm(q)
        x_norms = numpy.linalg.norm(matrix, axis=1)

        # Guard against zero norms
        if q_norm == 0:
            q_norm = 1.0
        x_norms = numpy.where(x_norms == 0, 1.0, x_norms)

        similarities = (matrix @ q) / (x_norms * q_norm)

        top_indices = numpy.argsort(-similarities)[:limit]

        return [(ids[i], float(similarities[i])) for i in top_indices]
