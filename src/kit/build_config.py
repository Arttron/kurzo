import copy
import json
import os
import re
from pathlib import Path

Path.__module__  # silence unused import warning

DEFAULTS = {
    "languages": ["lt", "en", "ru"],
    "default_language": "lt",
    "modules": {
        "chat": {
            "enabled": True,
            "model": "qwen3:14b",
            "history_turns": 6,
            "kb_default": False,
        },
        "kb": {
            "enabled": True,
            "dir": "kb",
            "formats": ["md", "pdf", "docx", "xlsx", "csv"],
            "embed_model": "bge-m3",
            "chunk_max_chars": 1200,
            "top_k": 6,
            "docling": {
                "enabled": True,
                "tables": True,
                "ocr": {
                    "enabled": True,
                    "engine": "tesseract",
                    "langs": ["lit", "eng", "rus"],
                    "tessdata": "fast",
                    "force_full_page": False,
                    "min_confidence": 0.5,
                },
            },
            "rerank": {
                "enabled": True,
                "model": "BAAI/bge-reranker-v2-m3",
                "rel_threshold": 0.2,
            },
            "watch": {
                "enabled": True,
                "paths": [],
                "interval_s": 10,
            },
        },
        "reconcile": {
            "enabled": True,
            "vat_rate": 0.21,
            "tolerance": 0.01,
        },
        "channels": {
            "enabled": True,
            # each channel is off until the customer turns it on and adds a bot token
            "telegram": {
                "enabled": False,
                "allowed_chat_ids": [],
                "use_kb": True,
                "kb_ids": ["main"],
                "quote_sources": False,
            },
            # WhatsApp and Viber deliver messages by webhook: they need a public HTTPS address
            "whatsapp": {"enabled": False, "allowed_chat_ids": [], "use_kb": True, "kb_ids": ["main"], "quote_sources": False},
            "viber": {"enabled": False, "allowed_chat_ids": [], "use_kb": True, "kb_ids": ["main"], "quote_sources": False},
        },
        # model providers (Ollama / vLLM / SGLang / OpenAI-compatible URL); allow_remote lets customers use servers outside localhost/LAN
        "providers": {"enabled": True, "allow_remote": False},
    },
}

KNOWN_LANGUAGES = ("lt", "en", "ru")
KNOWN_FORMATS = ("md", "txt", "pdf", "docx", "xlsx", "csv")
OCR_ENGINES = ("tesseract",)
TESSDATA = ("fast", "best")
DEFAULT_PATH = Path(__file__).parent / "build.json"


def _merge(default, value, path):
    """Recursive merge of *value* over *default*."""
    if isinstance(default, dict):
        if not isinstance(value, dict):
            raise ValueError(f"{path}: expected an object")
        for key in value:
            if key not in default:
                raise ValueError(f"{path}.{key}: unknown setting")
        result = copy.deepcopy(default)
        for key in default:
            if key in value:
                result[key] = _merge(default[key], value[key], f"{path}.{key}")
        return result
    if isinstance(default, bool):
        if not isinstance(value, bool):
            raise ValueError(f"{path}: expected bool")
        return value
    if isinstance(default, int):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{path}: expected int")
        return value
    if isinstance(default, float):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{path}: expected float")
        return float(value)
    if isinstance(default, str):
        if not isinstance(value, str):
            raise ValueError(f"{path}: expected str")
        return value
    if isinstance(default, list):
        if not isinstance(value, list):
            raise ValueError(f"{path}: expected list")
        return value
    raise ValueError(f"{path}: unknown type {type(default).__name__}")


def _parse(data: dict) -> dict:
    """Validate and merge *data* against DEFAULTS."""
    allowed_top = {"languages", "default_language", "modules"}
    for key in data:
        if key not in allowed_top:
            raise ValueError(f"{key}: unknown top-level setting")

    merged = _merge(DEFAULTS, data, "build")

    # --- languages ---
    langs = merged["languages"]
    if not langs:
        raise ValueError("languages must not be empty")
    for lang in langs:
        if lang not in KNOWN_LANGUAGES:
            raise ValueError(f"unknown language: {lang!r}")
    if len(langs) != len(set(langs)):
        raise ValueError("duplicate languages")
    if merged["default_language"] not in langs:
        raise ValueError("default_language not in languages")

    mods = merged["modules"]

    # --- kb ---
    kb = mods["kb"]
    if not kb["formats"]:
        raise ValueError("kb.formats must not be empty")
    for fmt in kb["formats"]:
        if fmt not in KNOWN_FORMATS:
            raise ValueError(f"unknown format: {fmt!r}")
    ocr = kb["docling"]["ocr"]
    if ocr["engine"] not in OCR_ENGINES:
        raise ValueError(f"unknown ocr engine: {ocr['engine']!r}")
    if ocr["tessdata"] not in TESSDATA:
        raise ValueError(f"unknown tessdata: {ocr['tessdata']!r}")
    _lang_re = re.compile(r"^[a-z_]{3,16}$")
    for l in ocr["langs"]:
        if not _lang_re.match(l):
            raise ValueError(f"bad ocr lang: {l!r}")
    mc = ocr["min_confidence"]
    if not (0 <= mc <= 1):
        raise ValueError("min_confidence must be in [0, 1]")
    if kb["chunk_max_chars"] < 200:
        raise ValueError("chunk_max_chars must be >= 200")
    if kb["top_k"] < 1:
        raise ValueError("top_k must be >= 1")

    # --- chat ---
    if mods["chat"]["history_turns"] < 0:
        raise ValueError("history_turns must be >= 0")
    if mods["chat"]["kb_default"] and not kb["enabled"]:
        raise ValueError("chat.kb_default requires kb.enabled")

    # --- kb.rerank ---
    rt = kb["rerank"]["rel_threshold"]
    if not (0 <= rt <= 1):
        raise ValueError("rerank.rel_threshold must be in [0, 1]")

    # --- kb.watch ---
    watch = kb["watch"]
    if watch["interval_s"] < 1:
        raise ValueError("watch.interval_s must be >= 1")
    for p in watch["paths"]:
        if not isinstance(p, str):
            raise ValueError("watch paths must be strings")

    # --- reconcile ---
    rec = mods["reconcile"]
    if not (0 <= rec["vat_rate"] < 1):
        raise ValueError("vat_rate must be in [0, 1)")
    if rec["tolerance"] < 0:
        raise ValueError("tolerance must be >= 0")

    # --- channels.telegram ---
    tg = mods["channels"]["telegram"]
    for aid in tg["allowed_chat_ids"]:
        if not isinstance(aid, int):
            raise ValueError("allowed_chat_ids items must be ints")

    return merged


class BuildConfig:
    def __init__(self, data: dict | None = None):
        self._data = _parse(data or {})

    @property
    def languages(self) -> tuple:
        return tuple(self._data["languages"])

    @property
    def default_language(self) -> str:
        return self._data["default_language"]

    def get(self, path: str, default=None):
        parts = path.split(".")
        node = self._data["modules"]
        for p in parts:
            if not isinstance(node, dict) or p not in node:
                return default
            node = node[p]
        return node

    def enabled(self, path: str) -> bool:
        parts = path.split(".")
        node = self._data["modules"]
        for p in parts:
            if not isinstance(node, dict) or p not in node:
                raise KeyError(path)
            node = node[p]
            if "enabled" in node:
                if not node["enabled"]:
                    return False
        if "enabled" not in (self._data["modules"].get(parts[0], {}) or {}):
            raise KeyError(path)
        return True

    def extras(self) -> list[str]:
        result = []
        if self.enabled("kb.docling"):
            result.append("docling")
        if self.enabled("kb.rerank"):
            result.append("rerank")
        return result

    def enabled_modules(self) -> list[str]:
        result = []

        def _walk(modules_dict, parent_prefix=None):
            for key, val in modules_dict.items():
                if not isinstance(val, dict):
                    continue
                prefix = f"{parent_prefix}.{key}" if parent_prefix else key
                if "enabled" in val:
                    if self.enabled(prefix):
                        result.append(prefix)
                _walk(val, prefix)

        _walk(self._data["modules"])
        return result

    def replace(self, data: dict) -> None:
        """Validate *data* like the constructor and swap it in place (objects holding this config see the change)."""
        self._data = _parse(data)

    def to_dict(self):
        return copy.deepcopy(self._data)


def parse_build_config(data: dict) -> BuildConfig:
    return BuildConfig(data)


def load_build_config(path=None) -> BuildConfig:
    if path is None:
        path = os.environ.get("KIT_BUILD_CONFIG")
    if path is None:
        path = DEFAULT_PATH
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return BuildConfig(data)
