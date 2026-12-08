"""Tests for KbWatchers (per-KB watcher manager)."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from kit.build_config import BuildConfig
from kit.kb_watchers import KbWatchers


# ---------------------------------------------------------------------------
# Fake registry
# ---------------------------------------------------------------------------

class FakeRegistry:
    """Minimal KB registry stub for unit tests."""

    def __init__(self, metas: dict[str, dict]):
        self._metas = metas

    def get(self, kb_id: str):
        return self._metas.get(kb_id)

    def list(self):
        return list(self._metas.values())

    def store(self, kb_id: str):
        mock = MagicMock()
        mock.root = Path("/tmp/fake_kb")
        return mock

    def index(self, kb_id: str):
        return MagicMock()

    def view(self, kb_id: str):
        return BuildConfig()

    def watch_state_path(self, kb_id: str) -> Path:
        return Path(f"/tmp/fake_kb/{kb_id}/watch.json")


# ---------------------------------------------------------------------------
# Fake watcher factory
# ---------------------------------------------------------------------------

class FakeWatcher:
    """Records start/stop calls so tests can inspect them."""

    started = False
    stopped = False

    def __init__(self, kb_id: str):
        self.kb_id = kb_id
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


# ---------------------------------------------------------------------------
# Build config
# ---------------------------------------------------------------------------

def _make_build(kb_watch_enabled: bool = True):
    """Return a minimal build-like object with ``enabled()`` and ``get()``."""
    build = MagicMock()
    build.enabled = lambda path: kb_watch_enabled if path == "kb.watch" else True
    build.get = lambda path, default=None: default
    return build


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_get_unknown_kb_returns_none():
    registry = FakeRegistry({})
    managers = KbWatchers(registry, _make_build())
    assert managers.get("nonexistent") is None


def test_get_creates_watcher_for_known_kb():
    registry = FakeRegistry({"a": {"id": "a", "watch_paths": ["/tmp"]}})
    managers = KbWatchers(registry, _make_build())
    watcher = managers.get("a")
    assert watcher is not None


def test_start_skips_kb_without_watch_paths():
    registry = FakeRegistry({"a": {"id": "a", "watch_paths": []}})
    managers = KbWatchers(registry, _make_build())
    assert managers.start("a") is False


def test_start_starts_kb_with_watch_paths():
    registry = FakeRegistry({"a": {"id": "a", "watch_paths": ["/tmp"]}})
    started_ids = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        original_start = w.start

        def patched_start():
            started_ids.append(kb_id)
            original_start()

        w.start = patched_start
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    assert managers.start("a") is True
    assert "a" in started_ids


def test_start_all_starts_only_kbs_with_paths():
    registry = FakeRegistry({
        "a": {"id": "a", "watch_paths": ["/tmp"]},
        "b": {"id": "b", "watch_paths": []},
    })
    started_ids = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        original_start = w.start

        def patched_start():
            started_ids.append(kb_id)
            original_start()

        w.start = patched_start
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    managers.start_all()
    assert "a" in started_ids
    assert "b" not in started_ids


def test_restart_stops_old_and_starts_new():
    registry = FakeRegistry({"a": {"id": "a", "watch_paths": ["/tmp"]}})
    instances = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        instances.append(w)
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    managers.start("a")
    old_watcher = instances[-1]
    managers.restart("a")
    assert old_watcher.stopped is True
    new_watcher = instances[-1]
    assert new_watcher.started is True
    assert new_watcher is not old_watcher


def test_on_change_deleted_stops():
    registry = FakeRegistry({"x": {"id": "x", "watch_paths": ["/tmp"]}})
    instances = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        instances.append(w)
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    managers.start("x")
    managers.on_change("x", "deleted")
    assert instances[0].stopped is True
    # After deleted, get() creates a fresh watcher
    fresh = managers.get("x")
    assert fresh is not None
    assert fresh not in instances[:1]


def test_on_change_updated_restarts():
    registry = FakeRegistry({"x": {"id": "x", "watch_paths": ["/tmp"]}})
    instances = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        instances.append(w)
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    managers.start("x")
    managers.on_change("x", "updated")
    # Old stopped, new started
    assert instances[0].stopped is True
    assert instances[1].started is True


def test_on_change_created_restarts():
    registry = FakeRegistry({"x": {"id": "x", "watch_paths": ["/tmp"]}})
    instances = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        instances.append(w)
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    managers.on_change("x", "created")
    assert instances[0].started is True


def test_stop_all_stops_every_cached_watcher():
    registry = FakeRegistry({
        "a": {"id": "a", "watch_paths": ["/tmp"]},
        "b": {"id": "b", "watch_paths": ["/tmp"]},
    })
    instances = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        instances.append(w)
        return w

    managers = KbWatchers(registry, _make_build(), factory=factory)
    managers.start_all()
    managers.stop_all()
    for w in instances:
        assert w.stopped is True


def test_build_kb_watch_disabled_starts_nothing():
    registry = FakeRegistry({
        "a": {"id": "a", "watch_paths": ["/tmp"]},
    })
    instances = []

    def factory(kb_id):
        w = FakeWatcher(kb_id)
        instances.append(w)
        return w

    managers = KbWatchers(registry, _make_build(kb_watch_enabled=False), factory=factory)
    assert managers.start("a") is False
    managers.start_all()
    assert len(instances) == 0
