"""Tests for kit.kb_store and SearchIndex.index_markdown."""

import csv
from pathlib import Path

import pytest

from kit.build_config import BuildConfig
from kit.chunking import chunk_markdown
from kit.embed import EmbeddingError
from kit.kb_store import KbStore
from kit.search import SearchIndex
from kit.store import Store


def _build_no_docling():
    return BuildConfig({'modules': {'kb': {'docling': {'enabled': False}}}})


# -----------------------------------------------------------------------
# KbStore tests
# -----------------------------------------------------------------------

class TestKbStoreAddCsv:
    def test_add_csv_copies_original_and_creates_md(self, tmp_path):
        store = KbStore(tmp_path)
        csv_path = tmp_path / 'prices.csv'
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['Preke', 'Kaina'])
            w.writerow(['Varztai', '1.50'])
        md = store.add(csv_path, _build_no_docling())
        assert '| Preke | Kaina |' in md
        assert (store.originals / 'prices.csv').exists()
        assert (store.md_dir / 'prices.csv.md').exists()
        items = store.list()
        assert len(items) == 1
        assert items[0]['name'] == 'prices.csv'
        assert items[0]['has_original'] is True

    def test_add_md_no_original(self, tmp_path):
        store = KbStore(tmp_path)
        md_path = tmp_path / 'notes.md'
        md_path.write_text('# Notes\n\nSome content.\n')
        store.add(md_path, _build_no_docling())
        assert (store.md_dir / 'notes.md').exists()
        items = store.list()
        assert len(items) == 1
        assert items[0]['name'] == 'notes.md'
        assert items[0]['has_original'] is False


class TestKbStoreReadWrite:
    def test_read_write_roundtrip(self, tmp_path):
        store = KbStore(tmp_path)
        md_path = tmp_path / 'notes.md'
        md_path.write_text('# Hello\n\nWorld\n')
        store.add(md_path, _build_no_docling())
        assert store.read('notes.md') == '# Hello\n\nWorld\n'
        store.write('notes.md', '# Hello\n\nUpdated.\n')
        assert store.read('notes.md') == '# Hello\n\nUpdated.\n'

    def test_write_on_missing_raises(self, tmp_path):
        store = KbStore(tmp_path)
        with pytest.raises(FileNotFoundError):
            store.write('nope.md', 'content')

    def test_read_on_missing_raises(self, tmp_path):
        store = KbStore(tmp_path)
        with pytest.raises(FileNotFoundError):
            store.read('nope.md')


class TestKbStoreDelete:
    def test_delete_removes_and_returns_true(self, tmp_path):
        store = KbStore(tmp_path)
        md_path = tmp_path / 'notes.md'
        md_path.write_text('# Hi\n')
        store.add(md_path, _build_no_docling())
        assert store.delete('notes.md') is True
        assert store.list() == []

    def test_delete_on_empty_returns_false(self, tmp_path):
        store = KbStore(tmp_path)
        assert store.delete('ghost.md') is False


class TestKbStoreSafeName:
    def test_strips_path(self):
        assert KbStore.safe_name('../x') == 'x'

    def test_hidden_raises(self):
        with pytest.raises(ValueError, match='Bad document name'):
            KbStore.safe_name('.hidden')

    def test_empty_raises(self):
        with pytest.raises(ValueError, match='Bad document name'):
            KbStore.safe_name('')


class TestKbStoreAddUnsupported:
    def test_exe_raises_and_writes_nothing(self, tmp_path):
        store = KbStore(tmp_path)
        exe = tmp_path / 'bad.exe'
        exe.write_bytes(b'\x00')
        with pytest.raises(ValueError, match='Unsupported file type'):
            store.add(exe, _build_no_docling())
        assert not (store.originals / 'bad.exe').exists()
        assert store.list() == []


# -----------------------------------------------------------------------
# SearchIndex.index_markdown tests
# -----------------------------------------------------------------------

class TestSearchIndexMarkdown:
    def test_index_markdown_and_retrieve(self, tmp_path):
        def bad_embed(texts):
            raise EmbeddingError('no service')

        db_path = tmp_path / 'search.db'
        idx = SearchIndex(Store(str(db_path)), embedder=bad_embed)

        count = idx.index_markdown('a.md', '# H\n\nzebras', max_chars=1200)
        assert count >= 1

        results = idx.retrieve('zebras')
        assert len(results) >= 1
        assert results[0].doc == 'a.md'

        removed = idx.remove_doc('a.md')
        assert removed >= 1

        results = idx.retrieve('zebras')
        assert len(results) == 0
