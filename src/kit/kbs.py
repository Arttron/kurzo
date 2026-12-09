"""Knowledge-base registry: multiple KBs with per-KB parameter overrides."""

import json
import os
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path

from kit.ask_api import data_dir
from kit.build_config import BuildConfig
from kit.kb_store import KbStore
from kit.search import SearchIndex
from kit.store import Store

DEFAULT_ID = 'main'
RECONCILE_ID = 'reconcile'

_VALID_OCR_LANGS = {'lit', 'eng', 'rus'}

_KB_PARAM_KEYS = {
    'name', 'description', 'ocr_langs', 'ocr_full_page',
    'watch_paths', 'top_k', 'rel_threshold',
}


def kbs_root() -> Path:
    return data_dir() / 'kbs'


def _transliterate(s: str) -> str:
    """Drop diacritics (š -> s, ų -> u ...), keep ASCII letters, digits, '-' and spaces."""
    text = unicodedata.normalize('NFKD', s)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    # Keep only ASCII letters, digits, hyphens, spaces
    text = re.sub(r'[^a-z0-9- ]', '', text.lower())
    return text


class KbView:
    """BuildConfig look-alike for one KB: its own OCR and search params override the build values."""

    def __init__(self, build: BuildConfig, meta: dict):
        self._build = build
        self._meta = meta

    def get(self, path: str, default=None):
        overrides = {
            'kb.docling.ocr.langs': self._meta.get('ocr_langs'),
            'kb.docling.ocr.force_full_page': self._meta.get('ocr_full_page'),
            'kb.watch.paths': self._meta.get('watch_paths'),
            'kb.top_k': self._meta.get('top_k'),
            'kb.rerank.rel_threshold': self._meta.get('rel_threshold'),
        }
        val = overrides.get(path)
        if val is not None:
            return val
        return self._build.get(path, default)

    def enabled(self, path: str) -> bool:
        return self._build.enabled(path)


def validate_params(params: dict) -> dict:
    """Validate and clean KB parameter dict. Returns cleaned dict."""
    unknown = set(params.keys()) - _KB_PARAM_KEYS
    if unknown:
        raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")

    cleaned = {}

    # name
    if 'name' in params:
        name = params['name']
        if not isinstance(name, str):
            raise ValueError("name must be a string")
        name = name.strip()
        if not name or len(name) > 80:
            raise ValueError("name must be 1..80 chars after stripping")
        cleaned['name'] = name

    # description
    if 'description' in params:
        desc = params['description']
        if not isinstance(desc, str):
            raise ValueError("description must be a string")
        if len(desc) > 500:
            raise ValueError("description must be <= 500 chars")
        cleaned['description'] = desc

    # ocr_langs
    if 'ocr_langs' in params:
        langs = params['ocr_langs']
        if not isinstance(langs, list) or len(langs) == 0:
            raise ValueError("ocr_langs must be a non-empty list")
        for l in langs:
            if l not in _VALID_OCR_LANGS:
                raise ValueError(f"Invalid OCR lang: {l!r}")
        if len(langs) != len(set(langs)):
            raise ValueError("ocr_langs must not contain duplicates")
        cleaned['ocr_langs'] = list(langs)

    # ocr_full_page
    if 'ocr_full_page' in params:
        if not isinstance(params['ocr_full_page'], bool):
            raise ValueError("ocr_full_page must be a bool")
        cleaned['ocr_full_page'] = params['ocr_full_page']

    # watch_paths
    if 'watch_paths' in params:
        paths = params['watch_paths']
        if not isinstance(paths, list):
            raise ValueError("watch_paths must be a list")
        expanded = []
        for p in paths:
            if not isinstance(p, str):
                raise ValueError("watch_paths items must be strings")
            ep = os.path.expanduser(p)
            if not os.path.isabs(ep):
                raise ValueError(f"watch_paths must be absolute: {p!r}")
            expanded.append(ep)
        if len(expanded) != len(set(expanded)):
            raise ValueError("watch_paths must not contain duplicates")
        cleaned['watch_paths'] = expanded

    # top_k
    if 'top_k' in params:
        tk = params['top_k']
        if not isinstance(tk, int) or isinstance(tk, bool):
            raise ValueError("top_k must be an int")
        if tk < 1 or tk > 30:
            raise ValueError("top_k must be 1..30")
        cleaned['top_k'] = tk

    # rel_threshold
    if 'rel_threshold' in params:
        rt = params['rel_threshold']
        if isinstance(rt, bool) or not isinstance(rt, (int, float)):
            raise ValueError("rel_threshold must be a number")
        rt = float(rt)
        if rt < 0 or rt > 1:
            raise ValueError("rel_threshold must be 0..1")
        cleaned['rel_threshold'] = rt

    return cleaned


def new_meta(build: BuildConfig, name: str, description: str = '', **params) -> dict:
    """Build a new KB metadata dict with defaults from *build*."""
    validated = validate_params({'name': name, 'description': description, **params})
    return {
        'id': None,
        'name': validated.get('name', name.strip()),
        'description': validated.get('description', description),
        'ocr_langs': validated.get('ocr_langs', build.get('kb.docling.ocr.langs')),
        'ocr_full_page': validated.get('ocr_full_page', build.get('kb.docling.ocr.force_full_page')),
        'watch_paths': validated.get('watch_paths', []),
        'top_k': validated.get('top_k', build.get('kb.top_k')),
        'rel_threshold': validated.get('rel_threshold', build.get('kb.rerank.rel_threshold')),
        'system': False,
        'created': time.time(),
        'updated': time.time(),
    }


def _slug_from_name(name: str, existing_ids: set) -> str:
    """Create a unique slug from *name*, transliterating Lithuanian letters."""
    base = _transliterate(name)
    # Replace spaces with hyphens
    base = base.replace(' ', '-')
    # Strip leading/trailing hyphens, collapse runs
    base = re.sub(r'-{2,}', '-', base).strip('-')
    if not base:
        base = 'kb'
    if len(base) > 40:
        base = base[:40]
    candidate = base
    counter = 2
    while candidate in existing_ids:
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


def _save_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(str(tmp), str(path))


class KbRegistry:
    """Registry of knowledge bases with per-KB parameter overrides."""

    def __init__(self, build: BuildConfig, root: Path | None = None, scorer=None):
        self._build = build
        self._root = root or kbs_root()
        self.scorer = scorer
        self._lock = threading.RLock()
        self._stores: dict[str, KbStore] = {}
        self._indexes: dict[str, SearchIndex] = {}
        self._root.mkdir(parents=True, exist_ok=True)

    def _existing_ids(self) -> set[str]:
        ids = set()
        for entry in self._root.iterdir():
            if entry.is_dir() and (entry / 'kb.json').exists():
                ids.add(entry.name)
        return ids

    def migrate_legacy(self, legacy_dir: Path, legacy_index: Path, legacy_watch_paths: list[str]) -> bool:
        """Migrate single-KB legacy layout into DEFAULT_ID. Returns True if migrated."""
        with self._lock:
            if not legacy_dir.exists():
                return False
            existing = self._existing_ids()
            if existing:
                return False
            kb_path = self._root / DEFAULT_ID
            kb_path.mkdir(parents=True, exist_ok=True)
            # Move originals
            if (legacy_dir / 'originals').exists():
                shutil.move(str(legacy_dir / 'originals'), str(kb_path / 'originals'))
            # Move md
            if (legacy_dir / 'md').exists():
                shutil.move(str(legacy_dir / 'md'), str(kb_path / 'md'))
            # Move index
            if legacy_index.exists():
                # SQLite in WAL mode: the -wal/-shm files hold data not yet in the main file
                for suffix in ('', '-wal', '-shm'):
                    src = Path(str(legacy_index) + suffix)
                    if src.exists():
                        shutil.move(str(src), str(kb_path / ('index.sqlite' + suffix)))
            # Move watch state
            legacy_watch = legacy_dir / 'watch.json'
            if legacy_watch.exists():
                shutil.move(str(legacy_watch), str(kb_path / 'watch.json'))
            # Create metadata
            meta = {
                'id': DEFAULT_ID,
                'name': 'Pagrindinė',
                'description': '',
                'ocr_langs': self._build.get('kb.docling.ocr.langs'),
                'ocr_full_page': self._build.get('kb.docling.ocr.force_full_page'),
                'watch_paths': legacy_watch_paths,
                'top_k': self._build.get('kb.top_k'),
                'rel_threshold': self._build.get('kb.rerank.rel_threshold'),
                'system': False,
                'created': time.time(),
                'updated': time.time(),
            }
            _save_json(kb_path / 'kb.json', meta)
            # Invalidate caches
            self._stores.pop(DEFAULT_ID, None)
            self._indexes.pop(DEFAULT_ID, None)
            return True

    def ensure_defaults(self) -> None:
        """Create default KBs if they don't exist."""
        with self._lock:
            existing = self._existing_ids()
            if not existing:
                kb_path = self._root / DEFAULT_ID
                kb_path.mkdir(parents=True, exist_ok=True)
                meta = {
                    'id': DEFAULT_ID,
                    'name': 'Pagrindinė',
                    'description': '',
                    'ocr_langs': self._build.get('kb.docling.ocr.langs'),
                    'ocr_full_page': self._build.get('kb.docling.ocr.force_full_page'),
                    'watch_paths': [],
                    'top_k': self._build.get('kb.top_k'),
                    'rel_threshold': self._build.get('kb.rerank.rel_threshold'),
                    'system': False,
                    'created': time.time(),
                    'updated': time.time(),
                }
                _save_json(kb_path / 'kb.json', meta)

            # Always ensure RECONCILE_ID
            if RECONCILE_ID not in existing:
                rec_path = self._root / RECONCILE_ID
                rec_path.mkdir(parents=True, exist_ok=True)
                rec_meta = {
                    'id': RECONCILE_ID,
                    'name': 'Suderinimo dokumentai',
                    'description': '',
                    'ocr_langs': self._build.get('kb.docling.ocr.langs'),
                    'ocr_full_page': self._build.get('kb.docling.ocr.force_full_page'),
                    'watch_paths': [],
                    'top_k': self._build.get('kb.top_k'),
                    'rel_threshold': self._build.get('kb.rerank.rel_threshold'),
                    'system': True,
                    'created': time.time(),
                    'updated': time.time(),
                }
                _save_json(rec_path / 'kb.json', rec_meta)

            # Invalidate caches so fresh KbStore dirs are created
            self._stores.clear()
            self._indexes.clear()

    def list(self) -> list[dict]:
        """List all KBs with doc counts, system KBs last, sorted by name within groups."""
        with self._lock:
            metas = []
            for entry in self._root.iterdir():
                kb_json = entry / 'kb.json'
                if kb_json.exists():
                    meta = json.loads(kb_json.read_text(encoding='utf-8'))
                    # doc_count
                    store = self.store(entry.name)
                    meta['doc_count'] = len(store.list())
                    metas.append(meta)
            # Sort: non-system first (by name), then system (by name)
            non_system = sorted([m for m in metas if not m.get('system', False)], key=lambda m: m['name'])
            system = sorted([m for m in metas if m.get('system', False)], key=lambda m: m['name'])
            return non_system + system

    def get(self, kb_id: str) -> dict | None:
        """Get KB metadata by id."""
        with self._lock:
            kb_json = self._root / kb_id / 'kb.json'
            if not kb_json.exists():
                return None
            return json.loads(kb_json.read_text(encoding='utf-8'))

    def create(self, params: dict) -> dict:
        """Create a new KB. Returns its metadata."""
        with self._lock:
            if 'name' not in params:
                raise ValueError("name is required")
            p = validate_params(params)
            existing = self._existing_ids()
            kb_id = _slug_from_name(p['name'], existing)
            meta = new_meta(self._build, p['name'], p.get('description', ''), **{k: v for k, v in p.items() if k not in ('name', 'description')})
            meta['id'] = kb_id
            kb_path = self._root / kb_id
            kb_path.mkdir(parents=True, exist_ok=True)
            _save_json(kb_path / 'kb.json', meta)
            self._stores.pop(kb_id, None)
            self._indexes.pop(kb_id, None)
            return meta

    def update(self, kb_id: str, params: dict) -> dict:
        """Update KB parameters. Returns new metadata."""
        with self._lock:
            kb_json = self._root / kb_id / 'kb.json'
            if not kb_json.exists():
                raise KeyError(kb_id)
            meta = json.loads(kb_json.read_text(encoding='utf-8'))
            p = validate_params(params)
            for key, val in p.items():
                meta[key] = val
            meta['updated'] = time.time()
            _save_json(kb_json, meta)
            # Update the cached index in place (queries may be running on it)
            idx = self._indexes.get(kb_id)
            if idx is not None:
                idx.top_k = meta['top_k']
                idx.rel_threshold = meta['rel_threshold']
            return meta

    def delete(self, kb_id: str) -> None:
        """Delete a KB and its data."""
        with self._lock:
            meta = self.get(kb_id)
            if meta is None:
                raise KeyError(kb_id)
            if meta.get('system', False):
                raise ValueError(f"Cannot delete system KB {kb_id!r}")
            # Close cached index store
            idx = self._indexes.pop(kb_id, None)
            if idx is not None:
                idx.store.close()
            self._stores.pop(kb_id, None)
            kb_path = self._root / kb_id
            if kb_path.exists():
                shutil.rmtree(kb_path)

    def view(self, kb_id: str) -> KbView:
        """Get a KbView for the given KB."""
        with self._lock:
            meta = self.get(kb_id)
            if meta is None:
                raise KeyError(kb_id)
            return KbView(self._build, meta)

    def store(self, kb_id: str) -> KbStore:
        """Get (or create and cache) the KbStore for a KB."""
        with self._lock:
            if kb_id not in self._stores:
                self._stores[kb_id] = KbStore(self._root / kb_id)
            return self._stores[kb_id]

    def index(self, kb_id: str) -> SearchIndex:
        """Get (or create and cache) the SearchIndex for a KB."""
        with self._lock:
            if kb_id not in self._indexes:
                meta = self.get(kb_id)
                if meta is None:
                    raise KeyError(kb_id)
                idx_store = Store(self._root / kb_id / 'index.sqlite')
                self._indexes[kb_id] = SearchIndex(
                    idx_store,
                    scorer=self.scorer,
                    top_k=meta['top_k'],
                    rel_threshold=meta['rel_threshold'],
                )
            return self._indexes[kb_id]

    def watch_state_path(self, kb_id: str) -> Path:
        """Path to the watch state JSON for a KB."""
        with self._lock:
            return self._root / kb_id / 'watch.json'
