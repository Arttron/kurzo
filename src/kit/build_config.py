"""Build profile: which modules and UI languages a kit build includes."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MODULES = ("reconcile", "search", "rerank")
KNOWN_LANGUAGES = ("lt", "en", "ru")
DEFAULT_PATH = Path(__file__).parent / "build.json"


@dataclass(frozen=True)
class BuildConfig:
    modules: dict[str, bool] = field(default_factory=lambda: dict(zip(MODULES, [True] * len(MODULES))))
    languages: tuple[str, ...] = KNOWN_LANGUAGES
    default_language: str = "lt"

    def enabled(self, name: str) -> bool:
        if name not in self.modules:
            raise KeyError(name)
        return self.modules[name]

    def to_dict(self) -> dict[str, Any]:
        return {
            "modules": dict(self.modules),
            "languages": list(self.languages),
            "default_language": self.default_language,
        }


def parse_build_config(data: dict) -> BuildConfig:
    modules = data.get("modules", {})

    # Validate module keys
    for key in modules:
        if key not in MODULES:
            raise ValueError(f"unknown module: {key!r}")

    # Validate module values are bool
    for key, value in modules.items():
        if not isinstance(value, bool):
            raise ValueError(f"module {key!r} value must be bool, got {type(value).__name__}")

    # Missing modules default to True
    effective = dict(zip(MODULES, [True] * len(MODULES)))
    effective.update(modules)

    # rerank requires search
    if effective.get("rerank") and not effective.get("search"):
        raise ValueError("rerank requires search")

    # Languages
    languages_list = data.get("languages", list(KNOWN_LANGUAGES))

    if not isinstance(languages_list, list) or len(languages_list) == 0:
        raise ValueError("languages must be a non-empty list")

    for lang in languages_list:
        if lang not in KNOWN_LANGUAGES:
            raise ValueError(f"unknown language: {lang!r}")

    if len(languages_list) != len(set(languages_list)):
        raise ValueError("duplicate languages")

    # Default language
    default_language = data.get("default_language", languages_list[0])
    if default_language not in languages_list:
        raise ValueError(f"default_language {default_language!r} not in languages")

    return BuildConfig(
        modules=effective,
        languages=tuple(languages_list),
        default_language=default_language,
    )


def load_build_config(path: str | Path | None = None) -> BuildConfig:
    if path is None:
        env_path = os.environ.get("KIT_BUILD_CONFIG")
        if env_path is not None:
            path = env_path
        else:
            path = DEFAULT_PATH

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    return parse_build_config(data)
