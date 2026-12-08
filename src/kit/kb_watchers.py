"""One folder watcher per knowledge base."""

import threading

from kit.kb_watch import KbWatcher


class KbWatchers:
    """Manages a KbWatcher instance per knowledge-base id."""

    def __init__(self, registry, build, factory=None):
        self._registry = registry
        self._build = build
        self._factory = factory
        self._lock = threading.RLock()
        self._cache: dict[str, KbWatcher] = {}
        self._started: set[str] = set()

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    def _make_watcher(self, kb_id: str) -> KbWatcher:
        if self._factory is not None:
            return self._factory(kb_id)
        meta = self._registry.get(kb_id)
        return KbWatcher(
            self._registry.store(kb_id),
            lambda k=kb_id: self._registry.index(k),
            self._registry.view(kb_id),  # the KB's own OCR params
            paths=meta.get("watch_paths", []),
            state_path=self._registry.watch_state_path(kb_id),
        )

    # ------------------------------------------------------------------
    # Public API (all lock-guarded)
    # ------------------------------------------------------------------

    def get(self, kb_id: str) -> KbWatcher | None:
        """Return the cached watcher for *kb_id*, creating it if needed.

        Returns ``None`` when the KB does not exist in the registry.
        Does NOT start the watcher.
        """
        with self._lock:
            if self._registry.get(kb_id) is None:
                return None
            if kb_id not in self._cache:
                self._cache[kb_id] = self._make_watcher(kb_id)
            return self._cache[kb_id]

    def start(self, kb_id: str) -> bool:
        """Start the watcher for *kb_id* if conditions allow.

        Returns ``True`` when the watcher was actually started.
        """
        with self._lock:
            meta = self._registry.get(kb_id)
            if meta is None:
                return False
            if not self._build.enabled("kb.watch"):
                return False
            if not meta.get("watch_paths"):
                return False
            watcher = self.get(kb_id)
            if watcher is None:
                return False
            watcher.start()
            self._started.add(kb_id)
            return True

    def stop(self, kb_id: str) -> None:
        """Stop and forget the cached watcher for *kb_id*."""
        with self._lock:
            watcher = self._cache.pop(kb_id, None)
            if watcher is not None:
                watcher.stop()
            self._started.discard(kb_id)

    def restart(self, kb_id: str) -> None:
        """Stop the current watcher (if any) and start a fresh one."""
        with self._lock:
            self.stop(kb_id)
            self.start(kb_id)

    def start_all(self) -> None:
        """Start watchers for every KB in the registry."""
        with self._lock:
            for meta in self._registry.list():
                self.start(meta["id"])

    def stop_all(self) -> None:
        """Stop every cached watcher."""
        with self._lock:
            for watcher in self._cache.values():
                watcher.stop()
            self._cache.clear()
            self._started.clear()

    def on_change(self, kb_id: str, event: str) -> None:
        """React to a registry change event.

        ``'deleted'`` → stop the watcher.
        ``'created'`` / ``'updated'`` → restart the watcher.
        """
        if event == "deleted":
            self.stop(kb_id)
        elif event in ("created", "updated"):
            self.restart(kb_id)
