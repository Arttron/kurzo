"""Tests for src/kit/kbs.py — KB registry, view, migration."""

import json
import os
import shutil
import time
from pathlib import Path

from kit.build_config import BuildConfig
from kit.kbs import (
    DEFAULT_ID,
    RECONCILE_ID,
    KbRegistry,
    KbView,
    kbs_root,
    new_meta,
    validate_params,
)


def _tmp_root(tmp_path: Path) -> Path:
    """Override kbs_root to use tmp_path."""
    return tmp_path / 'kbs'


class TestSlugAndValidate:
    def test_create_slug_from_lithuanian(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        result = reg.create({'name': 'Kainynai ir sutartys'})
        assert result['id'] == 'kainynai-ir-sutartys'

    def test_duplicate_name_gets_suffix(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.create({'name': 'Kainynai ir sutartys'})
        second = reg.create({'name': 'Kainynai ir sutartys'})
        assert second['id'] == 'kainynai-ir-sutartys-2'

    def test_defaults_from_build(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        result = reg.create({'name': 'Test KB'})
        assert result['ocr_langs'] == build.get('kb.docling.ocr.langs')
        assert result['ocr_full_page'] == build.get('kb.docling.ocr.force_full_page')
        assert result['top_k'] == build.get('kb.top_k')
        assert result['rel_threshold'] == build.get('kb.rerank.rel_threshold')
        assert result['watch_paths'] == []
        assert result['system'] is False

    def test_transliterate_azuolas(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        result = reg.create({'name': 'Ąžuolas'})
        assert result['id'] == 'azuolas'

    def test_validate_empty_name_raises(self):
        import pytest
        with pytest.raises(ValueError, match='name must be 1..80'):
            validate_params({'name': '  '})

    def test_validate_bad_ocr_langs(self):
        import pytest
        with pytest.raises(ValueError, match='Invalid OCR lang'):
            validate_params({'name': 'X', 'ocr_langs': ['xx']})

    def test_validate_relative_watch_path(self):
        import pytest
        with pytest.raises(ValueError, match='absolute'):
            validate_params({'name': 'X', 'watch_paths': ['rel']})

    def test_validate_top_k_zero(self):
        import pytest
        with pytest.raises(ValueError, match='top_k must be 1..30'):
            validate_params({'name': 'X', 'top_k': 0})

    def test_validate_unknown_key(self):
        import pytest
        with pytest.raises(ValueError, match='Unknown keys'):
            validate_params({'name': 'X', 'bogus': 1})


class TestCRUD:
    def test_update_changes_params_and_time(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        created = reg.create({'name': 'Test'})
        kb_id = created['id']
        time.sleep(0.05)
        updated = reg.update(kb_id, {'top_k': 10})
        assert updated['top_k'] == 10
        assert updated['updated'] > created['updated']

    def test_get_returns_meta(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.create({'name': 'Alpha'})
        meta = reg.get('alpha')
        assert meta is not None
        assert meta['name'] == 'Alpha'

    def test_list_includes_doc_count_and_system_last(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.ensure_defaults()
        reg.create({'name': 'Zebra'})
        kb_list = reg.list()
        ids = [m['id'] for m in kb_list]
        # System KB (reconcile) must be last
        assert ids[-1] == RECONCILE_ID
        # doc_count present
        for m in kb_list:
            assert 'doc_count' in m
            assert m['doc_count'] == 0

    def test_delete_removes_folder(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        result = reg.create({'name': 'To Delete'})
        kb_id = result['id']
        kb_path = reg._root / kb_id
        assert kb_path.exists()
        reg.delete(kb_id)
        assert not kb_path.exists()

    def test_delete_system_raises(self, tmp_path):
        import pytest
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.ensure_defaults()
        with pytest.raises(ValueError):
            reg.delete(RECONCILE_ID)


class TestKbView:
    def test_view_get_ocr_langs(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.create({'name': 'Test', 'ocr_langs': ['eng']})
        view = reg.view('test')
        assert view.get('kb.docling.ocr.langs') == ['eng']

    def test_view_fallback_to_build(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.create({'name': 'Test'})
        view = reg.view('test')
        # A key not overridden should fall back to build
        assert view.get('kb.embed_model') == build.get('kb.embed_model')


class TestIndex:
    def test_index_cached_and_uses_meta_top_k(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.create({'name': 'Idx', 'top_k': 12})
        idx1 = reg.index('idx')
        idx2 = reg.index('idx')
        assert idx1 is idx2
        assert idx1.top_k == 12

    def test_update_changes_cached_index_params(self, tmp_path):
        build = BuildConfig()
        reg = KbRegistry(build, root=_tmp_root(tmp_path))
        reg.create({'name': 'Idx2', 'top_k': 5})
        idx1 = reg.index('idx2')
        reg.update('idx2', {'top_k': 15})
        idx2 = reg.index('idx2')
        assert idx1 is idx2
        assert idx2.top_k == 15


class TestMigrateLegacy:
    def test_migrate_moves_files(self, tmp_path):
        build = BuildConfig()
        root = _tmp_root(tmp_path)
        reg = KbRegistry(build, root=root)
        # Set up legacy structure
        legacy_dir = tmp_path / 'legacy_kb'
        legacy_dir.mkdir()
        (legacy_dir / 'originals').mkdir()
        (legacy_dir / 'md').mkdir()
        (legacy_dir / 'originals' / 'doc.pdf').write_bytes(b'%PDF')
        (legacy_dir / 'md' / 'doc.md').write_text('# Hello')
        legacy_index = tmp_path / 'legacy_index.sqlite'
        legacy_index.write_bytes(b'sqlite')
        legacy_watch = legacy_dir / 'watch.json'
        legacy_watch.write_text('{"a": 1}')
        watch_paths = ['/some/path']
        ok = reg.migrate_legacy(legacy_dir, legacy_index, watch_paths)
        assert ok is True
        # Verify files moved
        main_dir = root / DEFAULT_ID
        assert (main_dir / 'originals' / 'doc.pdf').exists()
        assert (main_dir / 'md' / 'doc.md').exists()
        assert (main_dir / 'index.sqlite').exists()
        assert (main_dir / 'watch.json').exists()
        # Metadata has watch_paths
        meta = reg.get(DEFAULT_ID)
        assert meta['watch_paths'] == ['/some/path']
        # Legacy moved away
        assert not (legacy_dir / 'originals').exists()
        assert not (legacy_dir / 'md').exists()
        assert not legacy_index.exists()
        assert not legacy_watch.exists()

    def test_second_migrate_returns_false(self, tmp_path):
        build = BuildConfig()
        root = _tmp_root(tmp_path)
        reg = KbRegistry(build, root=root)
        legacy_dir = tmp_path / 'legacy_kb'
        legacy_dir.mkdir()
        (legacy_dir / 'originals').mkdir()
        (legacy_dir / 'md').mkdir()
        legacy_index = tmp_path / 'legacy_index.sqlite'
        legacy_index.write_bytes(b'sqlite')
        reg.migrate_legacy(legacy_dir, legacy_index, [])
        # Now there is a KB — second call should return False
        legacy_dir2 = tmp_path / 'legacy_kb2'
        legacy_dir2.mkdir()
        (legacy_dir2 / 'originals').mkdir()
        (legacy_dir2 / 'md').mkdir()
        legacy_index2 = tmp_path / 'legacy_index2.sqlite'
        legacy_index2.write_bytes(b'sqlite')
        ok2 = reg.migrate_legacy(legacy_dir2, legacy_index2, [])
        assert ok2 is False


def test_migrate_legacy_moves_sqlite_wal_files(tmp_path):
    from kit.build_config import BuildConfig
    from kit.kbs import KbRegistry
    legacy = tmp_path / 'kb'
    (legacy / 'md').mkdir(parents=True)
    idx = tmp_path / 'index.sqlite'
    for suffix in ('', '-wal', '-shm'):
        (tmp_path / ('index.sqlite' + suffix)).write_text('x')
    reg = KbRegistry(BuildConfig(), root=tmp_path / 'kbs')
    assert reg.migrate_legacy(legacy, idx, [])
    for suffix in ('', '-wal', '-shm'):
        assert (tmp_path / 'kbs' / 'main' / ('index.sqlite' + suffix)).exists()
        assert not (tmp_path / ('index.sqlite' + suffix)).exists()


def test_create_with_description(tmp_path):
    from kit.build_config import BuildConfig
    from kit.kbs import KbRegistry
    reg = KbRegistry(BuildConfig(), root=tmp_path / 'kbs')
    meta = reg.create({'name': 'Sutartys ir aktai', 'description': 'Klientų sutartys', 'ocr_langs': ['lit']})
    assert meta['id'] == 'sutartys-ir-aktai'
    assert meta['description'] == 'Klientų sutartys'
    assert meta['ocr_langs'] == ['lit']
