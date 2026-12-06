# src/kit/config.py
"""Configuration for the kit application."""

import os
from dataclasses import dataclass

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"

@dataclass(frozen=True)
class Settings:
    ollama_url: str


def get_settings() -> Settings:
    """Read KIT_OLLAMA_URL environment variable and return Settings.

    If the variable is unset or empty, fall back to DEFAULT_OLLAMA_URL.
    The value is stripped of surrounding whitespace and any trailing '/'.
    It must start with http:// or https://, otherwise ValueError is raised.
    """
    raw = os.getenv("KIT_OLLAMA_URL", "")
    if raw is None:
        raw = ""
    value = raw.strip()
    if not value:
        value = DEFAULT_OLLAMA_URL
    # Strip trailing slash
    if value.endswith("/"):
        value = value.rstrip("/")
    if not value.startswith("http://") and not value.startswith("https://"):
        raise ValueError(f"KIT_OLLAMA_URL must start with http:// or https://, got {raw!r}")
    return Settings(ollama_url=value)
