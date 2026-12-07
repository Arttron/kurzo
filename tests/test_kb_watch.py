"""Tests for kit.kb_watch — polling folder watcher."""

import csv
import os
import time
from pathlib import Path

import pytest

from kit.build_config import BuildConfig
from kit.embed import EmbeddingError
from kit.kb_store import KbStore
from kit.kb_watch import KbWatcher
from kit.search import SearchIndex
from kit.store import Store


def _build():
    return BuildConfig({'modules': {'kb': {'docling': {'enabled': False}}}})


def _bad_embed(texts):
    raise EmbeddingError('no service')


def _bump(path, t):
    """Bump mtime of *path* to *t* (nanoseconds)."""
    os.utime(path, ns=(t, t))


def _next_t():
    """Monotonic timestamp in ns (tests don't depend on clock)."""
    return int(time.time() * 1e9) + 1000


class TestKbWatcherNewFiles:
    """New .md and .csv in a watched folder are added."""

    def test_scan_adds_md_and_csv(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        md_file = watch_dir / 'guide.md'
        md_file.write_text('# Guide\n\nzebras are wild\n', encoding='utf-8')
        _bump(md_file, t)

        csv_file = watch_dir / 'data.csv'
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['Item', 'Qty'])
            w.writerow(['Apples', '5'])
        _bump(csv_file, t + 1)

        result = watcher.scan()
        names = set(result['added'])
        assert 'guide.md' in names
        assert 'data.csv' in names

        kb_names = {d['name'] for d in kb.list()}
        assert 'guide.md' in kb_names
        assert 'data.csv' in kb_names

        hits = idx.retrieve('zebras')
        assert len(hits) >= 1
        assert any(h.doc == 'guide.md' for h in hits)


class TestKbWatcherNoChange:
    """Second scan with no changes reports nothing."""

    def test_no_change(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        (watch_dir / 'a.md').write_text('# A\n', encoding='utf-8')
        _bump(watch_dir / 'a.md', t)

        watcher.scan()
        result2 = watcher.scan()
        assert result2['added'] == []
        assert result2['updated'] == []
        assert result2['removed'] == []
        assert result2['reindexed_md'] == []


class TestKbWatcherModify:
    """Modify an md file -> updated, retrieve finds new word."""

    def test_modify_md(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        md_file = watch_dir / 'a.md'
        md_file.write_text('# A\n\nold word\n', encoding='utf-8')
        _bump(md_file, t)
        watcher.scan()

        t2 = _next_t()
        md_file.write_text('# A\n\nnew word mango\n', encoding='utf-8')
        _bump(md_file, t2)
        result = watcher.scan()
        assert 'a.md' in result['updated']

        hits = idx.retrieve('mango')
        assert len(hits) >= 1
        assert any(h.doc == 'a.md' for h in hits)


class TestKbWatcherDelete:
    """Delete a csv -> removed, kb.list() no longer has it."""

    def test_delete_csv(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        csv_file = watch_dir / 'data.csv'
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow(['x'])
        _bump(csv_file, t)
        watcher.scan()
        csv_file.unlink()

        result = watcher.scan()
        assert 'data.csv' in result['removed']
        kb_names = {d['name'] for d in kb.list()}
        assert 'data.csv' not in kb_names


class TestKbWatcherHiddenAndNested:
    """Nested subfolder picked up; hidden and Office lock files ignored."""

    def test_hidden_ignored_nested_found(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        sub = watch_dir / 'sub'
        sub.mkdir(parents=True)

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        (sub / 'deep.md').write_text('deep', encoding='utf-8')
        _bump(sub / 'deep.md', t)
        (watch_dir / '.secret.md').write_text('hidden', encoding='utf-8')
        _bump(watch_dir / '.secret.md', t + 1)
        (watch_dir / '~$lock.docx').write_bytes(b'lock')
        _bump(watch_dir / '~$lock.docx', t + 2)
        (watch_dir / 'bad.exe').write_bytes(b'\x00')
        _bump(watch_dir / 'bad.exe', t + 3)

        result = watcher.scan()
        names = set(result['added'] + result['updated'])
        assert 'deep.md' in names
        assert '.secret.md' not in names
        assert '~$lock.docx' not in names
        assert 'bad.exe' not in names


class TestKbWatcherDuplicateNames:
    """Same file name in two subfolders -> second gets parent-dir prefix."""

    def test_duplicate_name_prefixed(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        sub1 = watch_dir / 'sub1'
        sub2 = watch_dir / 'sub2'
        sub1.mkdir(parents=True)
        sub2.mkdir(parents=True)

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        (sub1 / 'notes.md').write_text('sub1', encoding='utf-8')
        _bump(sub1 / 'notes.md', t)
        (sub2 / 'notes.md').write_text('sub2', encoding='utf-8')
        _bump(sub2 / 'notes.md', t + 1)

        result = watcher.scan()
        all_names = set(result['added'] + result['updated'])
        assert 'notes.md' in all_names
        assert 'sub2__notes.md' in all_names


class TestKbWatcherUnsupportedError:
    """Unsupported-but-listed failure: .png with docling disabled -> error, not repeated."""

    def test_png_error_not_repeated(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        png = watch_dir / 'photo.png'
        png.write_bytes(b'\x89PNG')
        t = _next_t()
        _bump(png, t)

        result = watcher.scan()
        assert 'photo.png' in result['errors']

        result2 = watcher.scan()
        assert 'photo.png' not in result2['errors']


class TestKbWatcherHandEdit:
    """Hand edit an md in kb store -> reindexed_md on next scan; step-1 writes NOT reported."""

    def test_hand_edit_reindexed(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        md_file = watch_dir / 'hand.md'
        md_file.write_text('# Hand\n\noriginal\n', encoding='utf-8')
        _bump(md_file, t)

        # First scan
        watcher.scan()

        # Hand edit the md file directly in KB store
        t2 = _next_t()
        kb_path = kb.md_path('hand.md')
        kb_path.write_text('# Hand\n\nedited banana\n', encoding='utf-8')
        _bump(kb_path, t2)

        result = watcher.scan()
        assert 'hand.md' in result['reindexed_md']
        hits = idx.retrieve('banana')
        assert len(hits) >= 1
        assert any(h.doc == 'hand.md' for h in hits)

    def test_step1_writes_not_reindexed(self, tmp_path):
        """When step-1 writes an md file in this same scan, it is NOT reported as reindexed_md."""
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        md_file = watch_dir / 'fresh.md'
        md_file.write_text('# Fresh\n\nkiwi\n', encoding='utf-8')
        _bump(md_file, t)

        result = watcher.scan()
        assert 'fresh.md' in result['added']
        assert 'fresh.md' not in result['reindexed_md']


class TestKbWatcherStatePersist:
    """State persists: new watcher with same kb and paths after scan -> nothing new."""

    def test_state_persists(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])

        t = _next_t()
        (watch_dir / 'persist.md').write_text('persist', encoding='utf-8')
        _bump(watch_dir / 'persist.md', t)
        watcher.scan()

        # New watcher instance
        watcher2 = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)])
        result = watcher2.scan()
        assert result['added'] == []


class TestKbWatcherStartStop:
    """start()/stop() with short interval."""

    def test_start_stop(self, tmp_path):
        watch_dir = tmp_path / 'watched'
        watch_dir.mkdir()

        kb = KbStore(tmp_path / 'kb')
        idx = SearchIndex(Store(':memory:'), embedder=_bad_embed)
        build = _build()
        watcher = KbWatcher(kb, lambda: idx, build, paths=[str(watch_dir)], interval_s=0.05)

        watcher.start()
        assert watcher.status()['running'] is True

        # Create a file and wait for it to be picked up
        (watch_dir / 'auto.md').write_text('auto', encoding='utf-8')
        deadline = time.time() + 2
        while time.time() < deadline:
            if watcher.status()['files'] >= 1:
                break
            time.sleep(0.02)

        watcher.stop()
        assert watcher.status()['running'] is False
        assert watcher.status()['files'] >= 1


def test_watched_file_does_not_replace_uploaded_doc(tmp_path):
    kb = KbStore(tmp_path / 'kb')
    index = SearchIndex(Store(':memory:'), embedder=_bad_embed)
    up = tmp_path / 'upload' / 'notes.md'
    up.parent.mkdir()
    up.write_text('# Įkeltas\n\nRankinis dokumentas', encoding='utf-8')
    kb.add(up, _build())

    watched = tmp_path / 'watched'
    watched.mkdir()
    (watched / 'notes.md').write_text('# Aplankas\n\nIš aplanko', encoding='utf-8')
    w = KbWatcher(kb, lambda: index, _build(), paths=[str(watched)], interval_s=1)
    result = w.scan()
    assert result['added'] == ['watched__notes.md']
    assert kb.read('notes.md').startswith('# Įkeltas')

    (watched / 'notes.md').unlink()
    assert w.scan()['removed'] == ['watched__notes.md']
    assert [d['name'] for d in kb.list()] == ['notes.md']
