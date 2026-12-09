"""Background re-indexing of knowledge-base documents after the embedding model changes."""

import threading
import time
from typing import Callable


class Reindexer:
    """Re-embeds every document of every knowledge base in a background thread (after the embedding model changed)."""

    def __init__(self, get_registry: Callable, build):
        self._get_registry = get_registry
        self._build = build
        self._lock = threading.Lock()
        self._running = False
        self._done = 0
        self._total = 0
        self._current: str | None = None
        self._error: str | None = None
        self._needed = False
        self._finished: float | None = None

    @property
    def _chunk_max(self) -> int:
        return self._build.get("kb.chunk_max_chars", 1200)

    def status(self) -> dict:
        with self._lock:
            return {
                "running": self._running,
                "done": self._done,
                "total": self._total,
                "current": self._current,
                "error": self._error,
                "needed": self._needed,
                "finished": self._finished,
            }

    def mark_needed(self) -> None:
        with self._lock:
            self._needed = True

    def start(self) -> bool:
        with self._lock:
            if self._running:
                return False
            self._running = True
            self._done = 0
            self._total = 0
            self._error = None
            self._current = None
            self._finished = None
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _run(self) -> None:
        reg = self._get_registry()
        try:
            jobs = [
                (kb["id"], d["name"])
                for kb in reg.list()
                for d in reg.store(kb["id"]).list()
            ]
            with self._lock:
                self._total = len(jobs)

            for kb_id, name in jobs:
                with self._lock:
                    self._current = f"{kb_id}/{name}"
                md = reg.store(kb_id).read(name)
                reg.index(kb_id).index_markdown(name, md, self._chunk_max)
                with self._lock:
                    self._done += 1
        except Exception as exc:
            with self._lock:
                self._error = str(exc)
        finally:
            with self._lock:
                self._running = False
                self._current = None
                self._finished = time.time()
                if self._error is None:
                    self._needed = False

    def run_sync(self) -> None:
        """Same as _run but executes in the caller thread (for tests)."""
        with self._lock:
            self._running = True
        self._run()
