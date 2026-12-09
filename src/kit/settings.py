"""Runtime settings: editable overrides layered on top of the build config."""

from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path

from kit.ask_api import data_dir

logger = logging.getLogger(__name__)

EDITABLE = (
    'chat.history_turns', 'chat.kb_default',
    'kb.top_k', 'kb.docling.ocr.langs', 'kb.docling.ocr.force_full_page',
    'kb.rerank.rel_threshold',
    'kb.watch.interval_s',
    'reconcile.vat_rate', 'reconcile.tolerance',
    'channels.telegram.enabled', 'channels.telegram.allowed_chat_ids',
    'channels.telegram.kb_ids', 'channels.telegram.quote_sources',
)

OCR_LANGS = ('lit', 'eng', 'rus')


def settings_path() -> Path:
    return data_dir() / 'settings.json'


def load_overrides() -> dict:
    path = settings_path()
    if not path.exists():
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if k in EDITABLE}


def save_overrides(overrides: dict) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(overrides, f, indent=2, ensure_ascii=False)


def _parent_path(path: str) -> str | None:
    """Return the parent segment path (e.g. 'kb.docling.ocr' for 'kb.docling.ocr.langs')."""
    parts = path.rsplit('.', 1)
    return parts[0] if len(parts) > 1 else None


def _has_enabled_flag(modules: dict, segment_path: str) -> bool:
    """Check whether a node at *segment_path* has an 'enabled' key."""
    node = modules
    for part in segment_path.split('.'):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return isinstance(node, dict) and 'enabled' in node


def available(build, path: str) -> bool:
    """Setting is shown only if its module is enabled in the build config.

    Channel toggles (*channels.telegram.*) are always shown when
    *channels* itself is enabled, even if the channel is off.
    Sub-modules with their own ``enabled`` flag (kb.docling.ocr,
    kb.rerank, kb.watch) require that parent to be enabled.
    """
    try:
        top = path.split('.')[0]

        # Channel toggles: require channels module enabled
        if top == 'channels':
            return build.enabled('channels')

        # Sub-module paths with their own enabled flag
        parent = _parent_path(path)
        if parent and _has_enabled_flag(build._data['modules'], parent):
            return build.enabled(parent)

        # Top-level module check
        return build.enabled(top)
    except (KeyError, TypeError):
        return False


def validate(path: str, value):
    """Extra checks beyond the type checks of build_config.

    Raises ``ValueError`` with a short message on failure.
    """
    if path == 'chat.history_turns':
        if not isinstance(value, int) or isinstance(value, bool) or not (0 <= value <= 50):
            raise ValueError('chat.history_turns must be 0..50')

    elif path == 'kb.top_k':
        if not isinstance(value, int) or isinstance(value, bool) or not (1 <= value <= 30):
            raise ValueError('kb.top_k must be 1..30')

    elif path == 'kb.watch.interval_s':
        if not isinstance(value, int) or isinstance(value, bool) or not (2 <= value <= 3600):
            raise ValueError('kb.watch.interval_s must be 2..3600')

    elif path == 'kb.rerank.rel_threshold':
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not (0 <= value <= 1):
            raise ValueError('kb.rerank.rel_threshold must be 0..1')

    elif path == 'kb.docling.ocr.langs':
        if not isinstance(value, list) or len(value) == 0:
            raise ValueError('kb.docling.ocr.langs must be a non-empty list')
        if len(value) != len(set(value)):
            raise ValueError('kb.docling.ocr.langs must not contain duplicates')
        for lang in value:
            if lang not in OCR_LANGS:
                raise ValueError(f'unknown OCR lang: {lang!r}')

    elif path == 'kb.watch.paths':
        if not isinstance(value, list):
            raise ValueError('kb.watch.paths must be a list')
        expanded = []
        for p in value:
            if not isinstance(p, str):
                raise ValueError('kb.watch.paths items must be strings')
            ep = os.path.expanduser(p)
            if not os.path.isabs(ep):
                raise ValueError(f'kb.watch.paths: {ep!r} is not an absolute path')
            expanded.append(ep)
        return expanded

    elif path == 'channels.telegram.kb_ids':
        if not isinstance(value, list):  # empty list = answer without the knowledge bases
            raise ValueError('channels.telegram.kb_ids must be a list of KB ids')
        if len(value) != len(set(value)):
            raise ValueError('channels.telegram.kb_ids must be a list of KB ids')
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ValueError('channels.telegram.kb_ids must be a list of KB ids')
        return value

    # Everything else passes through (type checked by build_config)
    return value


def _set_nested(data: dict, path: str, value):
    """Set data['modules'][...path...] = value."""
    parts = path.split('.')
    node = data['modules']
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def apply(build, base: dict, overrides: dict) -> None:
    data = copy.deepcopy(base)
    for path, value in overrides.items():
        _set_nested(data, path, value)
    build.replace(data)


def values(build) -> dict:
    return {p: build.get(p) for p in EDITABLE if available(build, p)}


class SettingsService:
    def __init__(self, build, on_change=None):
        self.build = build
        self.base = build.to_dict()
        self.on_change = on_change
        self.overrides = load_overrides()
        try:
            apply(build, self.base, self.overrides)
        except ValueError:
            logger.warning('Bad saved settings — ignoring overrides')
            self.overrides = {}
            apply(build, self.base, {})

    def get(self) -> dict:
        return {
            'values': values(self.build),
            'overrides': sorted(self.overrides),
        }

    def patch(self, changes: dict) -> dict:
        for key in changes:
            if key not in EDITABLE:
                raise ValueError(f'{key}: not editable')
            if not available(self.build, key):
                raise ValueError(f'{key}: not editable')

        validated = {}
        for key, value in changes.items():
            validated[key] = validate(key, value)

        new = {**self.overrides, **validated}
        try:
            apply(self.build, self.base, new)
        except ValueError:
            apply(self.build, self.base, self.overrides)
            raise

        self.overrides = new
        save_overrides(new)
        changed = set(changes)
        if self.on_change:
            self.on_change(changed)
        return self.get()

    def reset(self, keys: list[str] | None = None) -> dict:
        if keys is None:
            keys = list(self.overrides.keys())
        for key in keys:
            self.overrides.pop(key, None)
        apply(self.build, self.base, self.overrides)
        save_overrides(self.overrides)
        removed = set(keys)
        if self.on_change:
            self.on_change(removed)
        return self.get()
